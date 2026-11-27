# epever
Programa para leer por Modbus RTU un cargador solar EPEVER Tracer1210AN o un inversor EPEVER IPower-Plus (IP4000-41-Plus).
# 📡 Epever Modbus → ThingsBoard (Raspberry Pi)

Sistema para lectura de datos de equipos EPEVER vía Modbus RTU en Raspberry Pi y envío a ThingsBoard utilizando archivos intermedios. El perfil de lectura se selecciona en `config_tb.json` con `device_type`.

## 🧩 Arquitectura del Sistema

```text
Equipo EPEVER (Tracer o inversor IPower-Plus, Modbus RS485)
                │
                ▼
        Raspberry Pi (UART interno)
                │
    ┌───────────────────────────────┐
    │ Script 1: epevercsv_qod.py    │
    │ - Lectura Modbus por perfil   │
    │ - Promedios + QoD             │
    │ - Guarda CSV mensual          │
    │ - Genera archivo NOTB         │
    └───────────────┬───────────────┘
                    │
        ┌───────────▼───────────┐
        │ Carpeta DATOS         │
        │ YYMM_IDMAC.csv        │
        │ ..._inverter.csv      │
        └───────────┬───────────┘
                    │
        ┌───────────▼───────────┐
        │ Carpeta NOTB          │
        │ NO_YYMM_IDMAC.txt     │
        │ ..._inverter.txt      │
        └───────────┬───────────┘
                    │
    ┌───────────────▼──────────────┐
    │ Script 2: notb_to_tb.py      │
    │ - Lee archivos NOTB          │
    │ - Envía a ThingsBoard        │
    │ - Borra archivo enviado      │
    └───────────────┬──────────────┘
                    │
                    ▼
              ThingsBoard Cloud
```


## 📁 Estructura de Directorios

El instalador usa la ruta real del proyecto. La estructura típica es:
```text

/home/pi/epever/
│
├── install.sh
├── epevercsv_qod.py
├── notb_to_tb.py
├── epever_config.py
├── Inversor.md
├── config_tb.json
├── DATOS/
└── NOTB/
```

## ⚙️ Requisitos del Sistema

- Raspberry Pi (recomendado RPi 3B+ o superior)
- Raspberry Pi OS con acceso a Internet
- Python 3.9–3.11 (recomendado; `pymodbus==2.5.3` no está probado en 3.12+)
- `git` instalado
- Puerto UART interno habilitado
- Equipo EPEVER compatible con Modbus RTU:
  - Cargador solar Tracer1210AN, o
  - Inversor IPower-Plus IP4000-41-Plus (T)

---

## 🚀 Instalación desde GitHub en Raspberry Pi (recomendada)

Estos pasos se ejecutan directamente en el Raspberry Pi, con el controlador
Epever conectado por RS485 al UART.

### 1️⃣ Instalar Git

```bash
sudo apt update
sudo apt install -y git
```

### 2️⃣ Clonar el repositorio

```bash
cd ~
git clone https://github.com/Ferivas/epever.git
cd epever
```

La instalación se hará en la ruta donde se clone el repositorio. En este
ejemplo será `/home/pi/epever`.

### 3️⃣ Ejecutar el instalador

```bash
chmod +x install.sh
sudo ./install.sh
```

Para inicializar directamente el perfil del inversor IP4000-41-Plus:

```bash
DEVICE_TYPE=inverter sudo -E ./install.sh
```

El instalador se encarga de:

- Instalar `python3-venv`, `pyserial`, `requests` y `pymodbus==2.5.3`.
- Crear el entorno virtual `venv/`.
- Habilitar el UART nativo y deshabilitar la consola serial.
- Añadir el usuario al grupo `dialout`.
- Crear `DATOS/`, `NOTB/` y `config_tb.json` si no existen.
- Configurar `device_type: "tracer"` o `device_type: "inverter"`.
- Crear, habilitar e iniciar los servicios systemd.
- Configurar los servicios con la ruta real del proyecto y el usuario que
  invocó `sudo`.

### 4️⃣ Configurar el token de ThingsBoard

Se puede pasar durante la instalación:

```bash
TB_URL=https://thingsboard.cloud TB_TOKEN=tu_token_real sudo -E ./install.sh
```

O editar el archivo después de instalar:

```bash
nano ~/epever/config_tb.json
```

```json
{
  "url": "https://thingsboard.cloud",
  "token": "tu_token_real",
  "scan_interval_sec": 30,
  "cfg_retry_sec": 10,
  "device_type": "tracer",
  "serial_port": "/dev/serial0",
  "baudrate": 115200,
  "slave_id": null,
  "read_interval_sec": 5,
  "log_interval_min": 5,
  "timeout_sec": 2.0,
  "read_retries": 3,
  "read_retry_delay_sec": 0.2,
  "inter_read_delay_sec": 0.1
}
```

`slave_id: null` hace que se use el valor por defecto del perfil: `1` para el
Tracer y `3` para el inversor IP4000-41-Plus.

Sin un token real, `notb_to_tb.service` queda instalado y habilitado, pero no
arranca hasta que se configure. El instalador valida la configuración con:

```bash
~/epever/venv/bin/python ~/epever/notb_to_tb.py --check-config
```

Si devuelve error, corrige `config_tb.json` y arranca el servicio:

```bash
sudo systemctl start notb_to_tb.service
```

### 5️⃣ Reiniciar si el instalador modificó el UART

Si el instalador añadió `enable_uart=1`, eliminó la consola serial o añadió el
usuario a `dialout`, hay que reiniciar:

```bash
sudo reboot
```

### 6️⃣ Verificar la instalación

```bash
systemctl status epever-modbus.service
systemctl status notb_to_tb.service
```

Logs en tiempo real:

```bash
journalctl -u epever-modbus.service -f
journalctl -u notb_to_tb.service -f
```

### Actualizar una instalación existente

```bash
cd ~/epever
git pull
sudo ./install.sh
```

`install.sh` es idempotente y conserva `config_tb.json`, `DATOS/` y `NOTB/`.
Volverá a generar las unidades systemd y actualizará las dependencias del
entorno virtual.

### Solución de problemas rápida

- `/dev/serial0` no existe: revisar `enable_uart=1`, la consola serial y
  reiniciar el Raspberry Pi.
- Error de permisos en el puerto serial: confirmar que el usuario está en el
  grupo `dialout` y reiniciar o cerrar sesión.
- `epever-modbus.service` inactivo: revisar `device_type`, `slave_id` y puerto
  con `epevercsv_qod.py --check-config`, y probar `--read-once`.
- `notb_to_tb.service` inactivo: ejecutar `--check-config` y revisar
  `config_tb.json`.
- Ver los últimos errores de un servicio:

```bash
journalctl -u epever-modbus.service -n 50 --no-pager
journalctl -u notb_to_tb.service -n 50 --no-pager
```

---

## 🔧 Instalación Manual Paso a Paso (alternativa)

Usar esta sección solo si no se quiere ejecutar `install.sh`. El instalador
automático ya realiza todos estos pasos.

### 1️⃣ Crear carpeta del proyecto

```bash
mkdir -p /home/pi/epever
cd /home/pi/epever
mkdir DATOS NOTB
```

Copiar dentro:
- `install.sh`
- `epevercsv_qod.py`
- `notb_to_tb.py`
- `epever_config.py`
- `Inversor.md`

---

### 2️⃣ Crear entorno virtual (virtualenv)

```bash
sudo apt update
sudo apt install python3-venv -y

cd /home/pi/epever
python3 -m venv venv
source venv/bin/activate
```

---

### 3️⃣ Instalar dependencias

Se usa una versión fija de pymodbus para estabilidad.

```bash
pip install pymodbus==2.5.3 pyserial requests
```

Verificar:

```bash
python -c "import pymodbus; print(pymodbus.__version__)"
```

Debe mostrar:

```text
2.5.3
```

---

### 4️⃣ Configuración del UART del Raspberry

Editar `/boot/firmware/config.txt` (Raspberry Pi OS Bookworm) o
`/boot/config.txt` (versiones anteriores).

Añadir:

```text
enable_uart=1
```

Deshabilitar consola serial:

```bash
sudo raspi-config
```

Seleccionar `Interface Options → Serial Port` y responder:

- Login shell: `NO`
- Serial port hardware: `YES`

Reiniciar:

```bash
sudo reboot
```

---

## 📊 Script 1: Lectura Modbus

`epevercsv_qod.py` realiza:

- Lecturas Modbus cada 5 segundos.
- Promedios cada N minutos.
- Cálculo de QoD (Quality of Data).
- Guarda archivo mensual en `DATOS`.
- Genera archivo espejo en `NOTB`.

Perfiles disponibles:

- `device_type: "tracer"` → cargador solar Tracer1210AN.
- `device_type: "inverter"` → inversor IP4000-41-Plus.

Comandos de diagnóstico:

```bash
# Valida device_type, puerto, baudrate y slave_id
venv/bin/python epevercsv_qod.py --check-config

# Lee una vez e imprime los valores sin escribir archivos
venv/bin/python epevercsv_qod.py --read-once
```

Formato CSV del cargador (14 columnas):

```text
IDtrama,Fecha,Hora,IDMAC,pv_v,pv_i,pv_pwr,bat_v,bat_i,bat_pwr,load_v,load_i,load_pwr,qod
```

Formato CSV del inversor (22 columnas):

```text
IDtrama,Fecha,Hora,IDMAC,device_type,dc_v,dc_i,dc_pwr,ac_v,ac_i,ac_pwr,ac_energy_wh,
dev_temp_c,hs_temp_c,status_raw,status_input,status_load,running,fault,overtemp,
ac_energy_acum,qod
```

---

## ☁ Script 2: Envío a ThingsBoard

`notb_to_tb.py`:

1. Escanea la carpeta `NOTB`.
2. Envía cada línea a ThingsBoard.
3. Si el envío es exitoso → borra el archivo.

El parser acepta las filas de 14 columnas del cargador, las antiguas de 20
columnas del inversor, las de 21 columnas con `ac_energy_wh` y las actuales de
22 columnas con `ac_energy_acum`.

Al actualizar desde la versión de 21 columnas, los archivos
`*_inverter.csv` y `*_inverter.txt` existentes se renombran a
`*.bak-<fecha>` para no mezclar cabeceras. Los backups no se reenvían ni se
borran: solo se procesan los `NO_*.txt`.

---

## 🔐 Archivo de Configuración JSON

Ubicación:
```text
<ruta-del-proyecto>/config_tb.json
```

Por ejemplo, si se clonó en `/home/pi/epever`:

```text
/home/pi/epever/config_tb.json
```

Contenido inicial:

```json
{
  "url": "https://thingsboard.cloud",
  "token": "ACCESS_TOKEN_DEL_DISPOSITIVO",
  "scan_interval_sec": 30,
  "cfg_retry_sec": 10,
  "device_type": "tracer",
  "serial_port": "/dev/serial0",
  "baudrate": 115200,
  "slave_id": null,
  "read_interval_sec": 5,
  "log_interval_min": 5,
  "timeout_sec": 2.0,
  "read_retries": 3,
  "read_retry_delay_sec": 0.2,
  "inter_read_delay_sec": 0.1
}
```

El archivo se crea automáticamente si no existe y tiene permisos `600`. Las
claves deben estar en minúscula. El script espera hasta que el token sea válido
antes de enviar datos.

`slave_id: null` usa el valor por defecto del perfil: `1` para `tracer` y `3`
para `inverter`. Se puede indicar un valor explícito si el equipo fue
configurado con otro ID.

Si existe el nombre antiguo `tb_config.json`, se migra automáticamente a
`config_tb.json` al arrancar.

El servicio systemd valida la configuración antes de arrancar mediante:

```bash
venv/bin/python notb_to_tb.py --check-config
```

Si el token sigue siendo el placeholder o la URL no es válida, el comando
devuelve error y systemd omite el arranque de `notb_to_tb.service`.

---

## 🔌 Ejemplo de configuración para inversor IP4000-41-Plus (T)

Para usar el inversor en lugar del cargador solar, el archivo
`config_tb.json` debe quedar así:

```json
{
  "url": "https://thingsboard.cloud",
  "token": "tu_token_real",
  "scan_interval_sec": 30,
  "cfg_retry_sec": 10,
  "device_type": "inverter",
  "serial_port": "/dev/serial0",
  "baudrate": 115200,
  "slave_id": 3,
  "read_interval_sec": 5,
  "log_interval_min": 5,
  "timeout_sec": 2.0,
  "read_retries": 3,
  "read_retry_delay_sec": 0.2,
  "inter_read_delay_sec": 0.1
}
```

Puntos importantes del inversor:

- Modelo: **EPEVER IP4000-41-Plus (T)**.
- ID de esclavo por defecto: **3**.
- Comunicación: **Modbus RTU, 115200 8N1**.
- Entrada DC de 48 V y salida AC de 100/110/120 VCA.
- El puerto RS-485 es aislado en los modelos de 48 V.
- También se acepta `"device_type": "ip4000_plus"` como alias de `"inverter"`.

Registros utilizados:

| Variable | Registro | Factor |
|---|---|---|
| Tensión de entrada DC | `0x3108` | `/100` |
| Corriente de entrada DC | `0x3109` | `/100` |
| Potencia de entrada DC | `0x310A/0x310B` | `/100` |
| Tensión de salida AC | `0x310C` | `/100` |
| Corriente de salida AC | `0x310D` | `/100` |
| Potencia de salida AC | `0x310E/0x310F` | `/100` |
| Temperatura del equipo | `0x3111` | `int16 /100` |
| Temperatura del disipador | `0x3112` | `int16 /100` |
| Estado de operación | `0x3202` | bits |
| Sobretemperatura | `0x2000` | discrete input |

Decodificación de estado:

- `status_input`: `0` normal, `1` tensión baja, `2` tensión alta, `3` sin entrada.
- `status_load`: `0` carga ligera, `1` media, `2` nominal, `3` sobrecarga.
- `running`: `1` en marcha, `0` en espera.
- `fault`: `1` falla, `0` normal.
- `overtemp`: `1` sobretemperatura, `0` normal.

Validar la configuración y hacer una lectura de prueba:

```bash
~/epever/venv/bin/python ~/epever/epevercsv_qod.py --check-config
~/epever/venv/bin/python ~/epever/epevercsv_qod.py --read-once --debug
```

La lectura del inversor se divide en bloques para no acceder a `0x3110`:

- `0x3108`, 8 registros: tensión/corriente/potencia DC y AC.
- `0x3111`, 2 registros: temperaturas.
- `0x3202`, 1 registro: estado.
- `0x2000`, 1 discrete input: sobretemperatura.

Si aparece `AVISO: error leyendo Modbus`, el log indica el bloque y el código
de error Modbus. Los parámetros `timeout_sec`, `read_retries`,
`read_retry_delay_sec` e `inter_read_delay_sec` permiten ajustar el tiempo de
respuesta y los reintentos.

Reiniciar el servicio después de cambiar `device_type` o el ID de esclavo:

```bash
sudo systemctl restart epever-modbus.service
```

Con el perfil `inverter` se generan archivos separados para no mezclar
esquemas:

```text
DATOS/YYMM_IDMAC_inverter.csv
NOTB/NO_YYMM_IDMAC_inverter.txt
state/ac_energy_acum.json
```

Campos enviados a ThingsBoard:

```text
dc_v, dc_i, dc_pwr, ac_v, ac_i, ac_pwr, ac_energy_wh,
dev_temp_c, hs_temp_c, status_raw, status_input, status_load,
running, fault, overtemp, ac_energy_acum, qod
```

`ac_energy_wh` es la energía entregada a la carga AC durante la ventana de 5
minutos. Se calcula integrando `ac_pwr` con el tiempo real transcurrido entre
lecturas:

```text
ac_energy_wh = suma(ac_pwr × Δt / 3600)
```

No es un contador acumulado del inversor. ThingsBoard puede sumar los valores
de cada ventana para obtener la energía diaria o mensual.

`ac_energy_acum` es el contador acumulado en Wh. Se le suma el mismo incremento
en cada lectura (cada `read_interval_sec`) y **no se reinicia** al cerrar la
ventana, así que crece de forma indefinida:

```text
ac_energy_acum += ac_pwr × Δt / 3600
```

El valor se guarda en `state/ac_energy_acum.json` al cerrar cada ventana y al
detener el servicio, por lo que sobrevive a reinicios. Para reiniciar el
contador basta con borrar ese archivo; si está corrupto, el servicio arranca en
0 y muestra un aviso.

> **Limitación:** `Inversor.md` no documenta SOC ni contadores de energía kWh,
> por lo que este perfil no los incluye. Tampoco se escriben bobinas ni
> registros de retención: la integración es solo de lectura.

---

## 🧰 Servicios systemd

`install.sh` genera estas unidades usando la ruta real del proyecto y el
usuario que invocó `sudo`. Los ejemplos siguientes usan `/home/pi/epever`.

### Servicio 1: Lectura Modbus

Archivo:
/etc/systemd/system/epever-modbus.service

Contenido:
```text
[Unit]
Description=Epever Modbus Reader
After=network.target

[Service]
User=pi
Group=pi
WorkingDirectory=/home/pi/epever
ExecCondition=/home/pi/epever/venv/bin/python /home/pi/epever/epevercsv_qod.py --check-config
ExecStart=/home/pi/epever/venv/bin/python /home/pi/epever/epevercsv_qod.py
Environment=PYTHONUNBUFFERED=1
Restart=always
RestartSec=5
Nice=10

[Install]
WantedBy=multi-user.target
```
---

### Servicio 2: Envío a ThingsBoard

Archivo:
/etc/systemd/system/notb_to_tb.service

Contenido:
```text
[Unit]
Description=Send NOTB data to ThingsBoard
After=network-online.target
Wants=network-online.target

[Service]
User=pi
Group=pi
WorkingDirectory=/home/pi/epever
ExecCondition=/home/pi/epever/venv/bin/python /home/pi/epever/notb_to_tb.py --check-config
ExecStart=/home/pi/epever/venv/bin/python /home/pi/epever/notb_to_tb.py
Environment=PYTHONUNBUFFERED=1
Restart=always
RestartSec=10
Nice=10

[Install]
WantedBy=multi-user.target
```
---

### Activar servicios

`install.sh` ya ejecuta estos comandos. Para hacerlo manualmente:

```bash
sudo systemctl daemon-reload
sudo systemctl enable epever-modbus.service
sudo systemctl enable notb_to_tb.service
sudo systemctl start epever-modbus.service
sudo systemctl start notb_to_tb.service
```

Ver estado:

```bash
systemctl status epever-modbus.service
systemctl status notb_to_tb.service
```

Si `notb_to_tb.service` está inactivo, revisar la configuración de ThingsBoard:

```bash
~/epever/venv/bin/python ~/epever/notb_to_tb.py --check-config
```

Si `epever-modbus.service` está inactivo, revisar la configuración del lector:

```bash
~/epever/venv/bin/python ~/epever/epevercsv_qod.py --check-config
```

Logs en tiempo real:

```bash
journalctl -u epever-modbus.service -f
journalctl -u notb_to_tb.service -f
```

---

## 📈 Verificación de Funcionamiento

1. Revisar carpeta `DATOS`:

```text
YYMM_IDMAC.csv              # cargador Tracer
YYMM_IDMAC_inverter.csv     # inversor IP4000-41-Plus
```

2. Revisar carpeta `NOTB`:

```text
NO_YYMM_IDMAC.txt              # cargador Tracer
NO_YYMM_IDMAC_inverter.txt     # inversor IP4000-41-Plus
```

3. Confirmar recepción en ThingsBoard.

---

## 🛡 Recomendaciones de Robustez

- Usar fuente de alimentación estable para el Raspberry Pi
- Cable RS485 corto y blindado
- Habilitar watchdog si se requiere operación 24/7
- Supervisar CPU:
  systemd-cgtop

---

## 📦 Archivos a Ignorar en GitHub

Agregar al .gitignore:

### Virtualenv
venv/
.env/

### Python
__pycache__/
*.pyc

### Datos locales
DATOS/
NOTB/

### Configuración sensible
config_tb.json
tb_config.json

---

## 🚀 Resultado Final

El sistema permitirá:

- Lectura robusta del bus Modbus Epever
- Perfiles seleccionables para cargador Tracer e inversor IP4000-41-Plus
- Cálculo de promedios y QoD
- Almacenamiento mensual de datos
- Envío automático a ThingsBoard
- Operación continua tras reinicio del Raspberry Pi
