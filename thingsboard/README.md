# Dashboard ThingsBoard — Inversores IP4000

Dashboard para todos los dispositivos con el perfil `inversorIP4000` en
`https://thingsboard.cloud`.

## Contenido

- `inversor_ip4000_dashboard.json`: dashboard exportable/importable.
- `provision_dashboard.py`: valida la instancia y crea/actualiza el dashboard
  mediante la API REST.
- `devices_coordinates.example.csv`: ejemplo para cargar `latitude` y
  `longitude` de cada inversor.
- `templates/`: plantillas de widgets basadas en el formato actual de
  ThingsBoard.

## Estructura del dashboard

Estados:

- `inversores`: estado raíz.
  - Mapa con todos los inversores.
  - Tabla con variables DC/AC, energía, estado y alarmas.
- `detalle_inversor`: estado de detalle.
  - Históricos de tensión, corriente y potencia DC.
  - Históricos de tensión, corriente y potencia AC.
  - Histórico de `ac_energy_wh`.

Alias:

- `Inversores IP4000`: todos los dispositivos del perfil `inversorIP4000`.
- `Inversor seleccionado`: entidad recibida desde el mapa o la tabla al
  navegar al detalle. Si se entra directamente al estado de detalle sin pasar
  por el mapa o la tabla, usa el primer inversor de la lista como entidad por
  defecto.

## Generar el JSON sin conectarse

```bash
python3 thingsboard/provision_dashboard.py --generate-only
```

Genera:

```text
thingsboard/inversor_ip4000_dashboard.json
```

Ese archivo también se puede importar manualmente desde ThingsBoard.

## Validar contra ThingsBoard Cloud

El script usa `TB_TOKEN` o, alternativamente, `TB_USERNAME` y `TB_PASSWORD`.

```bash
export TB_URL="https://thingsboard.cloud"
export TB_TOKEN="jwt_token_de_thingsboard"

python3 thingsboard/provision_dashboard.py --dry-run
```

El `--dry-run`:

- Verifica que existe el perfil `inversorIP4000`.
- Lista los dispositivos asignados.
- Comprueba las claves de telemetría.
- Avisa si falta `ac_energy_wh`.
- Avisa si faltan `latitude`/`longitude`.

No sube el dashboard.

## Crear o actualizar el dashboard

```bash
export TB_URL="https://thingsboard.cloud"
export TB_TOKEN="jwt_token_de_thingsboard"

python3 thingsboard/provision_dashboard.py
```

El script:

- Busca un dashboard con el título `Inversores IP4000`.
- Si existe, lo actualiza conservando su ID.
- Si no existe, lo crea.
- Imprime la URL final.

## Coordenadas del mapa

El mapa necesita `latitude` y `longitude` como atributos de servidor de cada
dispositivo. Si todavía no están cargados, usar un CSV:

```csv
deviceName,latitude,longitude
inversor-01,-34.901100,-56.164500
inversor-02,-34.902200,-56.165600
```

Y ejecutar:

```bash
python3 thingsboard/provision_dashboard.py \
  --coordinates thingsboard/devices_coordinates.example.csv
```

El script no crea ni borra dispositivos.

## Asignar un dispositivo al perfil

Si el inversor ya existe pero está en otro perfil, se puede asignar
explícitamente antes de cargar el dashboard:

```bash
python3 thingsboard/provision_dashboard.py \
  --assign-device "Inversor IP4000-41-Plus"
```

También se puede repetir `--assign-device` para varios dispositivos. El script
conserva el ID y las credenciales del dispositivo; solo cambia su perfil.

`--assign-device` se ejecuta incluso junto a `--dry-run`; `--dry-run` solo evita
subir el dashboard. Úsalo únicamente cuando quieras cambiar el perfil del
dispositivo.

## Telemetría esperada

El dashboard usa estas claves publicadas por `notb_to_tb.py`:

```text
dc_v, dc_i, dc_pwr
ac_v, ac_i, ac_pwr
ac_energy_wh
running, fault, overtemp
```

`ac_energy_wh` es la energía de cada ventana de 5 minutos. En el detalle se
muestra su histórico; para energía diaria o mensual, ThingsBoard puede sumar
los valores de las ventanas.

## Seguridad

No guardar el token en el repositorio. Pasarlo solo por variable de entorno:

```bash
export TB_TOKEN="..."
```

Si el token caduca, volver a obtenerlo desde ThingsBoard o usar
`TB_USERNAME`/`TB_PASSWORD`.
