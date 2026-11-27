# -*- coding: utf-8 -*-
import os
import sys
import time
import requests
from datetime import datetime

from epever_config import (
    CFG_FILE,
    config_is_valid,
    load_or_create_config,
)

# -----------------------------
# RUTAS
# -----------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
NOTB_DIR = os.path.join(BASE_DIR, "NOTB")


# -----------------------------
# PARSEO Y ENVIO
# -----------------------------
def optional_float(value):
    value = value.strip()
    return float(value) if value else None


def parse_line(line):
    parts = [part.strip() for part in line.strip().split(",")]

    try:
        if len(parts) == 14:
            (
                _,
                date_str,
                time_str,
                _mac,
                pv_v,
                pv_i,
                pv_p,
                bat_v,
                bat_i,
                bat_p,
                load_v,
                load_i,
                load_p,
                qod,
            ) = parts

            data = {
                "pv_v": float(pv_v),
                "pv_i": float(pv_i),
                "pv_pwr": float(pv_p),
                "bat_v": float(bat_v),
                "bat_i": float(bat_i),
                "bat_pwr": float(bat_p),
                "load_v": float(load_v),
                "load_i": float(load_i),
                "load_pwr": float(load_p),
                "qod": float(qod),
            }

        elif len(parts) in (20, 21, 22):
            ac_energy_wh = None
            ac_energy_acum = None

            if len(parts) == 22:
                (
                    _,
                    date_str,
                    time_str,
                    _mac,
                    _device_type,
                    dc_v,
                    dc_i,
                    dc_pwr,
                    ac_v,
                    ac_i,
                    ac_pwr,
                    ac_energy_wh,
                    dev_temp_c,
                    hs_temp_c,
                    status_raw,
                    status_input,
                    status_load,
                    running,
                    fault,
                    overtemp,
                    ac_energy_acum,
                    qod,
                ) = parts
            elif len(parts) == 21:
                (
                    _,
                    date_str,
                    time_str,
                    _mac,
                    _device_type,
                    dc_v,
                    dc_i,
                    dc_pwr,
                    ac_v,
                    ac_i,
                    ac_pwr,
                    ac_energy_wh,
                    dev_temp_c,
                    hs_temp_c,
                    status_raw,
                    status_input,
                    status_load,
                    running,
                    fault,
                    overtemp,
                    qod,
                ) = parts
            else:
                (
                    _,
                    date_str,
                    time_str,
                    _mac,
                    _device_type,
                    dc_v,
                    dc_i,
                    dc_pwr,
                    ac_v,
                    ac_i,
                    ac_pwr,
                    dev_temp_c,
                    hs_temp_c,
                    status_raw,
                    status_input,
                    status_load,
                    running,
                    fault,
                    overtemp,
                    qod,
                ) = parts

            data = {
                "dc_v": float(dc_v),
                "dc_i": float(dc_i),
                "dc_pwr": float(dc_pwr),
                "ac_v": float(ac_v),
                "ac_i": float(ac_i),
                "ac_pwr": float(ac_pwr),
                "dev_temp_c": float(dev_temp_c),
                "hs_temp_c": float(hs_temp_c),
                "qod": float(qod),
            }

            energy_value = optional_float(ac_energy_wh) if ac_energy_wh is not None else None
            if energy_value is not None:
                data["ac_energy_wh"] = energy_value

            acum_value = optional_float(ac_energy_acum) if ac_energy_acum is not None else None
            if acum_value is not None:
                data["ac_energy_acum"] = acum_value

            for key, raw in (
                ("status_raw", status_raw),
                ("status_input", status_input),
                ("status_load", status_load),
                ("running", running),
                ("fault", fault),
                ("overtemp", overtemp),
            ):
                value = optional_float(raw)
                if value is not None:
                    data[key] = value

        else:
            return None

        dt = datetime.strptime(
            f"{date_str} {time_str}",
            "%d/%m/%y %H:%M:%S",
        )
        ts = int(dt.timestamp() * 1000)

    except (TypeError, ValueError):
        return None

    return ts, data


def send_to_tb(tb_url, token, ts, data):
    url = f"{tb_url}/api/v1/{token}/telemetry"
    payload = {
        "ts": ts,
        "values": data,
    }
    r = requests.post(url, json=payload, timeout=5)
    return r.status_code == 200


def main():
    # -----------------------------
    # MODO DE VALIDACIÓN (systemd ExecCondition)
    # -----------------------------
    if "--check-config" in sys.argv[1:]:
        cfg = load_or_create_config()
        if config_is_valid(cfg):
            print("Configuración válida")
            return 0

        print(
            "Configuración no válida: define una URL http(s) y un token real "
            f"en {CFG_FILE}"
        )
        return 1

    # -----------------------------
    # LOOP PRINCIPAL
    # -----------------------------
    print("Enviador NOTB -> ThingsBoard iniciado")

    while True:
        cfg = load_or_create_config()

        scan_interval_sec = int(cfg["scan_interval_sec"])
        cfg_retry_sec = int(cfg["cfg_retry_sec"])

        if not config_is_valid(cfg):
            print("Esperando token valido en config_tb.json...")
            time.sleep(cfg_retry_sec)
            continue

        tb_url = cfg["url"].rstrip("/")
        tb_token = cfg["token"]

        try:
            files = sorted(
                f for f in os.listdir(NOTB_DIR)
                if f.startswith("NO_") and f.endswith(".txt")
            )

            for fname in files:
                path = os.path.join(NOTB_DIR, fname)
                print(f"Procesando {fname}")

                with open(path, "r") as f:
                    lines = f.readlines()

                if len(lines) <= 1:
                    continue

                all_sent = True

                for line in lines[1:]:
                    parsed = parse_line(line)
                    if not parsed:
                        continue

                    ts, data = parsed

                    if not send_to_tb(tb_url, tb_token, ts, data):
                        print("ERROR: fallo enviando a ThingsBoard")
                        all_sent = False
                        break

                    print(f"Enviado OK {ts}")

                if all_sent:
                    os.remove(path)
                    print(f"Archivo {fname} eliminado")

            time.sleep(scan_interval_sec)

        except Exception as e:
            print(f"ERROR general: {e}")
            time.sleep(10)


if __name__ == "__main__":
    sys.exit(main())
