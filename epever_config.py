# -*- coding: utf-8 -*-
"""Carga y validación compartida de config_tb.json."""

import json
import os
from urllib.parse import urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CFG_FILE = os.path.join(BASE_DIR, "config_tb.json")
LEGACY_CFG_FILE = os.path.join(BASE_DIR, "tb_config.json")

DEFAULT_CFG = {
    "url": "https://thingsboard.cloud",
    "token": "ACCESS_TOKEN_DEL_DISPOSITIVO",
    "scan_interval_sec": 30,
    "cfg_retry_sec": 10,
    "device_type": "tracer",
    "serial_port": "/dev/serial0",
    "baudrate": 115200,
    "slave_id": None,
    "read_interval_sec": 5,
    "log_interval_min": 5,
    "timeout_sec": 2.0,
    "read_retries": 3,
    "read_retry_delay_sec": 0.2,
    "inter_read_delay_sec": 0.1,
}

DEVICE_ALIASES = {
    "tracer": "tracer",
    "charger": "tracer",
    "inverter": "inverter",
    "ip4000": "inverter",
    "ip4000_plus": "inverter",
    "ip4000-plus": "inverter",
}

DEFAULT_SLAVE_ID = {
    "tracer": 1,
    "inverter": 3,
}


def migrate_legacy_config():
    """Migra tb_config.json (nombre antiguo) a config_tb.json."""
    if os.path.exists(CFG_FILE) or not os.path.exists(LEGACY_CFG_FILE):
        return

    try:
        os.replace(LEGACY_CFG_FILE, CFG_FILE)
        print("INFO: tb_config.json migrado a config_tb.json")
    except OSError as e:
        print(f"AVISO: No se pudo migrar tb_config.json: {e}")


def load_or_create_config():
    cfg_changed = False

    migrate_legacy_config()

    if not os.path.exists(CFG_FILE):
        cfg = DEFAULT_CFG.copy()
        cfg_changed = True
        print("INFO: config_tb.json creado con valores por defecto")
    else:
        try:
            with open(CFG_FILE, "r") as f:
                cfg = json.load(f)
        except Exception as e:
            print(f"AVISO: Error leyendo config_tb.json: {e}")
            cfg = DEFAULT_CFG.copy()
            cfg_changed = True

    for key, value in DEFAULT_CFG.items():
        if key not in cfg:
            cfg[key] = value
            cfg_changed = True

    if cfg_changed:
        with open(CFG_FILE, "w") as f:
            json.dump(cfg, f, indent=4, ensure_ascii=False)
            f.write("\n")

    return cfg


def config_is_valid(cfg):
    """Valida únicamente la configuración de ThingsBoard."""
    url = str(cfg.get("url", "")).strip()
    token = str(cfg.get("token", "")).strip()

    parsed_url = urlparse(url)
    if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc:
        return False

    if not token or token == DEFAULT_CFG["token"]:
        return False

    try:
        if int(cfg.get("scan_interval_sec", 0)) <= 0:
            return False
        if int(cfg.get("cfg_retry_sec", 0)) <= 0:
            return False
    except (TypeError, ValueError):
        return False

    return True


def normalize_device_type(value):
    key = str(value or "").strip().lower()
    return DEVICE_ALIASES.get(key)


def get_reader_config(cfg):
    """Devuelve la configuración normalizada del dispositivo de lectura."""
    device_type = normalize_device_type(cfg.get("device_type", "tracer"))
    if device_type is None:
        raise ValueError(
            "device_type inválido; usa 'tracer' o 'inverter'"
        )

    serial_port = str(cfg.get("serial_port", "/dev/serial0")).strip()
    if not serial_port:
        raise ValueError("serial_port no puede estar vacío")

    try:
        baudrate = int(cfg.get("baudrate", 115200))
    except (TypeError, ValueError):
        raise ValueError("baudrate debe ser un número entero")
    if not 1200 <= baudrate <= 921600:
        raise ValueError("baudrate fuera de rango")

    slave_raw = cfg.get("slave_id")
    if slave_raw is None or str(slave_raw).strip() == "":
        slave_id = DEFAULT_SLAVE_ID[device_type]
    else:
        try:
            slave_id = int(slave_raw)
        except (TypeError, ValueError):
            raise ValueError("slave_id debe ser un número entero")
    if not 1 <= slave_id <= 247:
        raise ValueError("slave_id debe estar entre 1 y 247")

    try:
        read_interval_sec = int(cfg.get("read_interval_sec", 5))
        log_interval_min = int(cfg.get("log_interval_min", 5))
        timeout_sec = float(cfg.get("timeout_sec", 2.0))
        read_retries = int(cfg.get("read_retries", 3))
        read_retry_delay_sec = float(cfg.get("read_retry_delay_sec", 0.2))
        inter_read_delay_sec = float(cfg.get("inter_read_delay_sec", 0.1))
    except (TypeError, ValueError):
        raise ValueError(
            "revisa read_interval_sec, log_interval_min, timeout_sec, "
            "read_retries y los retardos"
        )

    if read_interval_sec <= 0:
        raise ValueError("read_interval_sec debe ser mayor que cero")
    if log_interval_min <= 0:
        raise ValueError("log_interval_min debe ser mayor que cero")
    if timeout_sec <= 0:
        raise ValueError("timeout_sec debe ser mayor que cero")
    if read_retries < 1:
        raise ValueError("read_retries debe ser al menos 1")
    if read_retry_delay_sec < 0 or inter_read_delay_sec < 0:
        raise ValueError("los retardos no pueden ser negativos")

    return {
        "device_type": device_type,
        "serial_port": serial_port,
        "baudrate": baudrate,
        "slave_id": slave_id,
        "read_interval_sec": read_interval_sec,
        "log_interval_min": log_interval_min,
        "timeout_sec": timeout_sec,
        "read_retries": read_retries,
        "read_retry_delay_sec": read_retry_delay_sec,
        "inter_read_delay_sec": inter_read_delay_sec,
    }


def reader_config_is_valid(cfg):
    try:
        get_reader_config(cfg)
        return True
    except ValueError:
        return False
