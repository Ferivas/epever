# -*- coding: utf-8 -*-
"""
Lectura Modbus de un cargador solar EPEVER Tracer o de un inversor
EPEVER IPower-Plus (IP4000-41-Plus).

Perfil seleccionable mediante "device_type" en config_tb.json.
"""

import argparse
import csv
import json
import logging
import os
import signal
import sys
import time
from datetime import datetime

from pymodbus.client.sync import ModbusSerialClient

from epever_config import (
    get_reader_config,
    load_or_create_config,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATOS_DIR = os.path.join(BASE_DIR, "DATOS")
NOTB_DIR = os.path.join(BASE_DIR, "NOTB")
STATE_DIR = os.path.join(BASE_DIR, "state")
ENERGY_STATE_FILE = os.path.join(STATE_DIR, "ac_energy_acum.json")

TRACER_FIELDS = [
    "pv_v", "pv_i", "pv_pwr",
    "bat_v", "bat_i", "bat_pwr",
    "load_v", "load_i", "load_pwr",
]

INVERTER_FIELDS = [
    "dc_v", "dc_i", "dc_pwr",
    "ac_v", "ac_i", "ac_pwr", "ac_energy_wh",
    "dev_temp_c", "hs_temp_c",
    "status_raw", "status_input", "status_load",
    "running", "fault", "overtemp",
    "ac_energy_acum",
]

# Campos calculados por el programa, no leídos directamente por Modbus.
COMPUTED_FIELDS = {"ac_energy_wh", "ac_energy_acum"}

PROFILE_FIELDS = {
    "tracer": TRACER_FIELDS,
    "inverter": INVERTER_FIELDS,
}

PROFILE_SUFFIX = {
    "tracer": "",
    "inverter": "_inverter",
}

# Estos campos representan estados; se guarda el último valor de la ventana,
# no el promedio.
LAST_VALUE_FIELDS = {
    "status_raw", "status_input", "status_load",
    "running", "fault", "overtemp",
}


def get_mac_eth0():
    try:
        with open("/sys/class/net/eth0/address") as f:
            return f.read().strip().replace(":", "").upper()
    except OSError:
        return "UNKNOWNMAC"


DEVICE_MAC = get_mac_eth0()


def u32(low, high):
    return (high << 16) | low


def s16(value):
    return value - 0x10000 if value & 0x8000 else value


def energy_increment_wh(power_w, elapsed_sec):
    """Energía en Wh para un intervalo, a partir de potencia instantánea."""
    if power_w is None or elapsed_sec <= 0:
        return 0.0
    return power_w * elapsed_sec / 3600.0


# -----------------------------
# ENERGÍA ACUMULADA
# -----------------------------
def load_energy_acum():
    """Carga el contador persistente de energía AC.

    Si el archivo no existe, el contador arranca en cero. Si está corrupto,
    avisa y arranca en cero para no impedir el arranque del servicio.
    """
    try:
        with open(ENERGY_STATE_FILE, "r") as f:
            data = json.load(f)
        return float(data["ac_energy_acum"])
    except FileNotFoundError:
        return 0.0
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(
            f"AVISO: no se pudo leer {ENERGY_STATE_FILE} ({e}); "
            "el acumulado arranca en 0"
        )
        return 0.0


def save_energy_acum(value):
    """Guarda el contador de forma atómica (tmp + os.replace)."""
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        tmp = f"{ENERGY_STATE_FILE}.tmp"
        with open(tmp, "w") as f:
            json.dump(
                {
                    "ac_energy_acum": round(value, 4),
                    "updated": datetime.now().isoformat(timespec="seconds"),
                },
                f,
            )
            f.write("\n")
        os.replace(tmp, ENERGY_STATE_FILE)
    except OSError as e:
        print(f"AVISO: no se pudo guardar {ENERGY_STATE_FILE}: {e}")


def _handle_sigterm(_signum, _frame):
    raise KeyboardInterrupt


# -----------------------------
# DECODIFICACIÓN POR PERFIL
# -----------------------------
def parse_tracer(regs):
    """Registros 0x3100-0x310F del Tracer1210AN."""
    if not regs or len(regs) < 16:
        return None

    return {
        "pv_v": regs[0] / 100.0,
        "pv_i": regs[1] / 100.0,
        "pv_pwr": u32(regs[2], regs[3]) / 100.0,
        "bat_v": regs[4] / 100.0,
        "bat_i": regs[5] / 100.0,
        "bat_pwr": u32(regs[6], regs[7]) / 100.0,
        "load_v": regs[12] / 100.0,
        "load_i": regs[13] / 100.0,
        "load_pwr": u32(regs[14], regs[15]) / 100.0,
    }


def parse_inverter(power_regs, temp_regs, status, overtemp):
    """Registros 0x3108-0x310F y 0x3111-0x3112 del IP4000-41-Plus.

    Se leen en dos bloques para no incluir 0x3110, que no aparece documentado
    en Inversor.md y puede provocar una excepción de dirección ilegal.
    """
    if not power_regs or len(power_regs) < 8:
        return None

    values = {
        "dc_v": power_regs[0] / 100.0,
        "dc_i": power_regs[1] / 100.0,
        "dc_pwr": u32(power_regs[2], power_regs[3]) / 100.0,
        "ac_v": power_regs[4] / 100.0,
        "ac_i": power_regs[5] / 100.0,
        "ac_pwr": u32(power_regs[6], power_regs[7]) / 100.0,
    }

    if temp_regs and len(temp_regs) >= 2:
        values["dev_temp_c"] = s16(temp_regs[0]) / 100.0
        values["hs_temp_c"] = s16(temp_regs[1]) / 100.0
    else:
        values["dev_temp_c"] = None
        values["hs_temp_c"] = None

    if status is None:
        values.update({
            "status_raw": None,
            "status_input": None,
            "status_load": None,
            "running": None,
            "fault": None,
        })
    else:
        values.update({
            "status_raw": status,
            "status_input": (status >> 14) & 0x03,
            "status_load": (status >> 12) & 0x03,
            "running": status & 0x01,
            "fault": (status >> 1) & 0x01,
        })

    values["overtemp"] = None if overtemp is None else int(overtemp)
    return values


# -----------------------------
# MODBUS
# -----------------------------
def read_input_block(
    client,
    address,
    count,
    slave_id,
    retries,
    retry_delay_sec,
    label,
):
    for attempt in range(1, retries + 1):
        rr = client.read_input_registers(address, count, unit=slave_id)
        if not rr.isError():
            return rr.registers

        print(
            f"AVISO: fallo leyendo {label} (0x{address:04X}, "
            f"intento {attempt}/{retries}): {rr}"
        )
        if attempt < retries:
            time.sleep(retry_delay_sec)

    return None


def read_discrete_block(
    client,
    address,
    count,
    slave_id,
    retries,
    retry_delay_sec,
    label,
):
    for attempt in range(1, retries + 1):
        rr = client.read_discrete_inputs(address, count, unit=slave_id)
        if not rr.isError():
            return rr.bits

        print(
            f"AVISO: fallo leyendo {label} (0x{address:04X}, "
            f"intento {attempt}/{retries}): {rr}"
        )
        if attempt < retries:
            time.sleep(retry_delay_sec)

    return None


def read_sample(client, reader_cfg):
    device_type = reader_cfg["device_type"]
    slave_id = reader_cfg["slave_id"]
    retries = reader_cfg["read_retries"]
    retry_delay = reader_cfg["read_retry_delay_sec"]
    inter_delay = reader_cfg["inter_read_delay_sec"]

    if device_type == "tracer":
        regs = read_input_block(
            client, 0x3100, 16, slave_id,
            retries, retry_delay, "Tracer 0x3100",
        )
        return parse_tracer(regs)

    # 0x3108-0x310F: DC y AC. No incluir 0x3110.
    power_regs = read_input_block(
        client, 0x3108, 8, slave_id,
        retries, retry_delay, "inversor DC/AC 0x3108",
    )
    if not power_regs:
        return None

    time.sleep(inter_delay)
    temp_regs = read_input_block(
        client, 0x3111, 2, slave_id,
        retries, retry_delay, "inversor temperaturas 0x3111",
    )

    time.sleep(inter_delay)
    status_regs = read_input_block(
        client, 0x3202, 1, slave_id,
        retries, retry_delay, "inversor estado 0x3202",
    )

    time.sleep(inter_delay)
    discrete = read_discrete_block(
        client, 0x2000, 1, slave_id,
        retries, retry_delay, "inversor sobretemperatura 0x2000",
    )

    status = status_regs[0] if status_regs else None
    overtemp = discrete[0] if discrete else None
    return parse_inverter(power_regs, temp_regs, status, overtemp)


def make_client(reader_cfg):
    client = ModbusSerialClient(
        method="rtu",
        port=reader_cfg["serial_port"],
        baudrate=reader_cfg["baudrate"],
        parity="N",
        stopbits=1,
        bytesize=8,
        timeout=reader_cfg["timeout_sec"],
    )
    if not client.connect():
        raise RuntimeError(
            f"No se pudo conectar en {reader_cfg['serial_port']}"
        )
    return client


# -----------------------------
# ARCHIVOS
# -----------------------------
def get_datos_filename(dt, device_type):
    suffix = PROFILE_SUFFIX[device_type]
    return os.path.join(
        DATOS_DIR,
        f"{dt.strftime('%y%m')}_{DEVICE_MAC}{suffix}.csv",
    )


def get_notb_filename(dt, device_type):
    suffix = PROFILE_SUFFIX[device_type]
    return os.path.join(
        NOTB_DIR,
        f"NO_{dt.strftime('%y%m')}_{DEVICE_MAC}{suffix}.txt",
    )


def get_header(device_type):
    if device_type == "tracer":
        return [
            "IDtrama", "Fecha", "Hora", "IDMAC",
            *TRACER_FIELDS,
            "qod",
        ]

    return [
        "IDtrama", "Fecha", "Hora", "IDMAC", "device_type",
        *INVERTER_FIELDS,
        "qod",
    ]


def write_header_if_needed(filename, header):
    if not os.path.exists(filename):
        with open(filename, "w", newline="") as f:
            csv.writer(f).writerow(header)
        return

    with open(filename, "r", newline="") as f:
        current = next(csv.reader(f), [])

    if current == header:
        return

    backup = f"{filename}.bak-{datetime.now():%Y%m%d%H%M%S}"
    os.replace(filename, backup)
    print(f"AVISO: cabecera distinta en {filename}; guardado como {backup}")

    with open(filename, "w", newline="") as f:
        csv.writer(f).writerow(header)


def write_csv(filename, row):
    with open(filename, "a", newline="") as f:
        csv.writer(f).writerow(row)


def format_value(value):
    if value is None:
        return ""
    return round(value, 2)


def build_row(now, reader_cfg, averages, qod):
    device_type = reader_cfg["device_type"]
    row = [
        "A",
        now.strftime("%d/%m/%y"),
        now.strftime("%H:%M:%S"),
        DEVICE_MAC,
    ]

    if device_type == "inverter":
        row.append(device_type)

    row.extend(format_value(averages.get(field)) for field in PROFILE_FIELDS[device_type])
    row.append(qod)
    return row


# -----------------------------
# EJECUCIÓN
# -----------------------------
def print_values(reader_cfg, values):
    print(f"Perfil: {reader_cfg['device_type']}")
    print(
        f"Puerto: {reader_cfg['serial_port']} "
        f"@{reader_cfg['baudrate']} slave={reader_cfg['slave_id']} "
        f"timeout={reader_cfg['timeout_sec']}s"
    )
    for field in PROFILE_FIELDS[reader_cfg["device_type"]]:
        if field == "ac_energy_acum":
            print(
                f"  {field}: {format_value(load_energy_acum())} Wh "
                "(acumulado persistente)"
            )
            continue
        if field in COMPUTED_FIELDS:
            print(
                f"  {field}: (se calcula por ventana de "
                f"{reader_cfg['log_interval_min']} minutos)"
            )
            continue
        print(f"  {field}: {format_value(values.get(field))}")


def run_read_once(reader_cfg):
    client = make_client(reader_cfg)
    try:
        values = read_sample(client, reader_cfg)
        if not values:
            print("ERROR: no se pudo leer el dispositivo")
            return 1
        print_values(reader_cfg, values)
        return 0
    finally:
        client.close()


def run_loop(reader_cfg):
    device_type = reader_cfg["device_type"]
    fields = PROFILE_FIELDS[device_type]
    header = get_header(device_type)
    log_interval_min = reader_cfg["log_interval_min"]

    os.makedirs(DATOS_DIR, exist_ok=True)
    os.makedirs(NOTB_DIR, exist_ok=True)

    accumulators = {field: 0.0 for field in fields}
    counts = {field: 0 for field in fields}
    last_values = {field: None for field in fields}

    ok_count = 0
    total_count = 0
    current_slot = None
    energy_wh = 0.0
    energy_acum = load_energy_acum()
    last_loop_monotonic = None

    client = make_client(reader_cfg)
    print(f"Conectado: {device_type} (slave={reader_cfg['slave_id']})")
    print(f"MAC RPi: {DEVICE_MAC}")
    print(f"Energía AC acumulada: {format_value(energy_acum)} Wh")

    # systemd para el servicio con SIGTERM; así se guarda el acumulado antes
    # de salir en lugar de terminar sin ejecutar el bloque finally.
    signal.signal(signal.SIGTERM, _handle_sigterm)

    try:
        while True:
            now = datetime.now()
            slot_id = (now.day, now.hour, now.minute // log_interval_min)

            loop_started = time.monotonic()
            if last_loop_monotonic is None:
                elapsed_sec = reader_cfg["read_interval_sec"]
            else:
                elapsed_sec = loop_started - last_loop_monotonic
            last_loop_monotonic = loop_started

            if current_slot is None:
                current_slot = slot_id
            elif slot_id != current_slot:
                if ok_count > 0:
                    averages = {}
                    for field in fields:
                        if field == "ac_energy_wh":
                            averages[field] = energy_wh
                        elif field == "ac_energy_acum":
                            averages[field] = energy_acum
                        elif field in LAST_VALUE_FIELDS:
                            averages[field] = last_values[field]
                        elif counts[field]:
                            averages[field] = accumulators[field] / counts[field]
                        else:
                            averages[field] = None

                    qod = round((ok_count * 100.0) / total_count, 1)

                    datos_file = get_datos_filename(now, device_type)
                    notb_file = get_notb_filename(now, device_type)

                    write_header_if_needed(datos_file, header)
                    write_header_if_needed(notb_file, header)

                    row = build_row(now, reader_cfg, averages, qod)
                    write_csv(datos_file, row)
                    write_csv(notb_file, row)
                    save_energy_acum(energy_acum)

                    print(
                        f"Promedio guardado ({ok_count}/{total_count}) "
                        f"QOD={qod}% perfil={device_type}"
                    )

                for field in fields:
                    accumulators[field] = 0.0
                    counts[field] = 0
                    last_values[field] = None

                ok_count = 0
                total_count = 0
                current_slot = slot_id
                energy_wh = 0.0

            total_count += 1
            values = read_sample(client, reader_cfg)

            if values:
                if values.get("ac_pwr") is not None:
                    increment_wh = energy_increment_wh(
                        values["ac_pwr"], elapsed_sec
                    )
                    energy_wh += increment_wh
                    energy_acum += increment_wh

                for field in fields:
                    if field in COMPUTED_FIELDS:
                        continue

                    value = values.get(field)
                    if value is None:
                        continue

                    if field in LAST_VALUE_FIELDS:
                        last_values[field] = value
                    else:
                        accumulators[field] += value
                        counts[field] += 1

                ok_count += 1
            else:
                print("AVISO: error leyendo Modbus")

            time.sleep(reader_cfg["read_interval_sec"])

    except KeyboardInterrupt:
        print("\nFinalizando")
    finally:
        save_energy_acum(energy_acum)
        client.close()


def main():
    parser = argparse.ArgumentParser(
        description="Lector Modbus EPEVER Tracer / IPower-Plus"
    )
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="valida la configuración del lector y sale",
    )
    parser.add_argument(
        "--read-once",
        action="store_true",
        help="lee una vez, imprime los valores y sale",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="activa el log DEBUG de pymodbus",
    )
    args = parser.parse_args()

    if args.debug:
        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )

    cfg = load_or_create_config()

    try:
        reader_cfg = get_reader_config(cfg)
    except ValueError as e:
        print(f"Configuración del lector inválida: {e}")
        return 1

    if args.check_config:
        print(
            "Configuración del lector válida: "
            f"{reader_cfg['device_type']} "
            f"({reader_cfg['serial_port']} @ {reader_cfg['baudrate']}, "
            f"slave={reader_cfg['slave_id']}, "
            f"timeout={reader_cfg['timeout_sec']}s, "
            f"retries={reader_cfg['read_retries']})"
        )
        return 0

    try:
        if args.read_once:
            return run_read_once(reader_cfg)
        return run_loop(reader_cfg)
    except RuntimeError as e:
        print(f"ERROR: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
