# AGENTS.md

Two Python reader/sender scripts plus a systemd installer for EPEVER Modbus devices on a Raspberry Pi. The reader supports the Tracer1210AN solar charger and the IPower-Plus IP4000-41-Plus inverter, selected in `config_tb.json`. No package, build system, test suite, or lockfile.

## Layout / data flow

- `epevercsv_qod.py` — reads Modbus every 5s, averages over 5-minute windows, writes monthly CSV rows to `DATOS/` and an identical copy to `NOTB/`. Runs forever unless invoked with `--check-config` or `--read-once`.
- `notb_to_tb.py` — polls `NOTB/` every 30s, POSTs each data row to the ThingsBoard telemetry API, deletes a file only after all its rows send successfully. Runs forever unless invoked with `--check-config`.
- `epever_config.py` — shared config defaults, migration, and validation. Both scripts import it.
- `install.sh` — root installer: apt packages, `venv/`, UART setup, `config_tb.json`, and both systemd units.
- `Inversor.md` — source register map for the IP4000-41-Plus inverter.
- Scripts resolve paths from `__file__` (`BASE_DIR`), so `DATOS/`, `NOTB/` and `state/` live next to the scripts.

## Config and startup guards

- Canonical config is **`config_tb.json`**. Keys: `url`, `token`, `scan_interval_sec`, `cfg_retry_sec`, `device_type`, `serial_port`, `baudrate`, `slave_id`, `read_interval_sec`, `log_interval_min`, `timeout_sec`, `read_retries`, `read_retry_delay_sec`, `inter_read_delay_sec`. Missing keys are auto-added.
- `device_type` accepts `tracer` (aliases `charger`) and `inverter` (aliases `ip4000`, `ip4000_plus`, `ip4000-plus`).
- `slave_id: null` uses the profile default: **1** for Tracer, **3** for the IP4000-41-Plus. An explicit value overrides it.
- Legacy `tb_config.json` is migrated to `config_tb.json` automatically; do not add new references to the old name.
- `notb_to_tb.py --check-config` validates only the ThingsBoard URL/token/intervals and ignores `device_type`.
- `epevercsv_qod.py --check-config` validates device type, port, baudrate, slave ID, and intervals without opening the serial port.
- Both services use their respective `--check-config` as systemd `ExecCondition`; an invalid config skips the service instead of restart-looping.
- `install.sh` installs into its own directory and runs services as `$SUDO_USER` (override with `--user`). It creates config with `DEVICE_TYPE=${DEVICE_TYPE:-tracer}` and enables/starts both units.

## Device profiles / registers

- `tracer`: input registers `0x3100`, 16 regs. CSV schema is the original 14 columns; filenames stay `YYMM_IDMAC.csv` / `NO_YYMM_IDMAC.txt`.
- `inverter`: input registers `0x3108` (8 regs, DC/AC), `0x3111` (2 regs, temps), `0x3202` status, and discrete input `0x2000` overtemp. Do **not** read `0x3108` for 11 regs: it includes undocumented `0x3110` and may return illegal-address exceptions. CSV schema is 22 columns; filenames are `YYMM_IDMAC_inverter.csv` / `NO_YYMM_IDMAC_inverter.txt`.
- Inverter fields: `dc_v`, `dc_i`, `dc_pwr`, `ac_v`, `ac_i`, `ac_pwr`, `ac_energy_wh`, `dev_temp_c`, `hs_temp_c`, `status_raw`, `status_input`, `status_load`, `running`, `fault`, `overtemp`, `ac_energy_acum`.
- `ac_energy_wh` is computed, not a Modbus register: integrate `ac_pwr` with elapsed monotonic time over each 5-minute window (`sum(ac_pwr * dt / 3600)`). It is per-window energy, not a lifetime counter.
- `ac_energy_acum` is the lifetime counter in Wh: the same `ac_pwr * dt / 3600` increments are added to it on every read (`read_interval_sec`), and it is never reset per window. It is persisted in `state/ac_energy_acum.json` (atomic write via `tmp` + `os.replace`) at every window close and on SIGTERM, so it survives service restarts. Delete that file to reset the counter. If the file is missing or corrupt, the counter starts at 0 and only prints an `AVISO`.
- Adding a CSV column changes the header, so `write_header_if_needed` renames the current month's `DATOS/` and `NOTB/` files to `.bak-<timestamp>` and starts new ones. `notb_to_tb.py` only processes `NO_*.txt`, so those backups are neither re-sent nor deleted.
- Inverter status fields are last-value per window; the other fields are averaged. The 32-bit powers use low/high register order (`(high << 16) | low`).
- `Inversor.md` does not document SOC, kWh counters, or load-output registers, so the inverter profile has none. It is read-only: no coil or holding-register writes.
- `notb_to_tb.parse_line` supports 14-column Tracer rows plus old 20-column and 21-column inverter rows; it also accepts the current 22-column rows with `ac_energy_acum`, and skips malformed lines.

## Environment quirks

- Requires `pymodbus==2.5.3`. The code imports `pymodbus.client.sync.ModbusSerialClient` and calls `read_input_registers(..., unit=...)` / `read_discrete_inputs(..., unit=...)`; these API details differ in pymodbus 3.x, so do not "upgrade" the pin.
- Both profiles use 115200 8N1 on `/dev/serial0` by default. The inverter factory slave ID is 3. Modbus reads use `timeout_sec`, `read_retries`, `read_retry_delay_sec`, and an inter-block delay; a failed block is logged with its address and exception code.
- Device ID is the `eth0` MAC without colons; falls back to `UNKNOWNMAC`.
- UART changes (`enable_uart=1`, removing `console=serial0`) need a reboot. The service user must be in `dialout`.
- Changing `device_type`, port, or slave ID requires restarting `epever-modbus.service`.
- Target deployment is a Raspberry Pi, not necessarily `/home/pi/epever`; the installer uses the actual project path.

## Working on this repo

- Verify syntax with:
  ```bash
  bash -n install.sh
  python -m py_compile epever_config.py epevercsv_qod.py notb_to_tb.py
  ```
- There is no test suite. Exercise pure functions (`parse_tracer`, `parse_inverter`, `parse_line`, `get_reader_config`) directly; the scripts only run `main()` under `if __name__ == "__main__"`.
- Test `epevercsv_qod.py --check-config` with both profiles and `notb_to_tb.py --check-config` with placeholder/real cloud config.
- `--read-once` is the fastest hardware check: it prints decoded inverter values without writing CSV files. Add `--debug` to see pymodbus request/response frames and the specific failing block.
- The monthly output is one CSV and one `NO_*.txt` per profile/MAC; `notb_to_tb.py` processes every `NO_*` file and selects the parser by column count.
