#!/usr/bin/env python3
"""Genera y aprovisiona el dashboard de inversores EPEVER IP4000.

Uso:
    TB_TOKEN=... python thingsboard/provision_dashboard.py
    TB_TOKEN=... python thingsboard/provision_dashboard.py --dry-run
    python thingsboard/provision_dashboard.py --generate-only

El token se obtiene de ThingsBoard (JWT) y no se guarda en disco.
"""

import argparse
import copy
import csv
import json
import os
import sys
import uuid
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
DEFAULT_OUTPUT = BASE_DIR / "inversor_ip4000_dashboard.json"

DEFAULT_URL = "https://thingsboard.cloud"
DEFAULT_PROFILE = "inversorIP4000"
DEFAULT_TITLE = "Inversores IP4000"

STATE_MAIN = "inversores"
STATE_DETAIL = "detalle_inversor"

NAMESPACE = uuid.UUID("6f1c7c2e-2e57-4dd0-b31f-79c6c3f4f8a1")

PROFILE_KEYS = [
    "dc_v", "dc_i", "dc_pwr",
    "ac_v", "ac_i", "ac_pwr",
    "ac_energy_wh",
    "running", "fault", "overtemp",
]

CHART_KEYS = [
    ("dc_v", "Tensión DC", "V", 1, "#2196F3"),
    ("dc_i", "Corriente DC", "A", 2, "#03A9F4"),
    ("dc_pwr", "Potencia DC", "W", 1, "#0D47A1"),
    ("ac_v", "Tensión AC", "V", 1, "#FF9800"),
    ("ac_i", "Corriente AC", "A", 2, "#FF5722"),
    ("ac_pwr", "Potencia AC", "W", 1, "#E91E63"),
    ("ac_energy_wh", "Energía AC", "Wh", 2, "#4CAF50"),
]

TABLE_KEYS = [
    ("dc_v", "V DC", "V", 1, "#2196F3"),
    ("dc_i", "A DC", "A", 2, "#03A9F4"),
    ("dc_pwr", "W DC", "W", 1, "#0D47A1"),
    ("ac_v", "V AC", "V", 1, "#FF9800"),
    ("ac_i", "A AC", "A", 2, "#FF5722"),
    ("ac_pwr", "W AC", "W", 1, "#E91E63"),
    ("ac_energy_wh", "Energía AC", "Wh", 2, "#4CAF50"),
    ("running", "En marcha", "", 0, "#2E7D32"),
    ("fault", "Falla", "", 0, "#C62828"),
    ("overtemp", "Sobretemperatura", "", 0, "#D84315"),
]


def uid(name):
    return str(uuid.uuid5(NAMESPACE, name))


def load_template(name):
    with open(TEMPLATES_DIR / name, "r") as f:
        return json.load(f)


def latest_window():
    return {
        "displayValue": "",
        "selectedTab": 0,
        "realtime": {
            "realtimeType": 1,
            "interval": 1000,
            "timewindowMs": 60000,
            "quickInterval": "CURRENT_DAY",
            "hideInterval": False,
            "hideLastInterval": False,
            "hideQuickInterval": False,
        },
        "history": {
            "historyType": 0,
            "interval": 1000,
            "timewindowMs": 60000,
            "fixedTimewindow": {
                "startTimeMs": 0,
                "endTimeMs": 0,
            },
            "quickInterval": "CURRENT_DAY",
            "hideInterval": False,
            "hideLastInterval": False,
            "hideFixedInterval": False,
            "hideQuickInterval": False,
        },
        "aggregation": {
            "type": "NONE",
            "limit": 25000,
        },
    }


def table_key(name, label, units, decimals, color, index):
    return {
        "name": name,
        "type": "timeseries",
        "label": label,
        "color": color,
        "settings": {
            "columnWidth": "0px",
            "useCellStyleFunction": False,
            "useCellContentFunction": False,
        },
        "_hash": round(0.1 + index / 100.0, 6),
        "units": units,
        "decimals": decimals,
    }


def map_key(name, label, units, decimals, color, index):
    return {
        "name": name,
        "type": "timeseries",
        "label": label,
        "color": color,
        "settings": {},
        "_hash": round(0.2 + index / 100.0, 6),
        "aggregationType": None,
        "units": units,
        "decimals": decimals,
        "funcBody": None,
        "usePostProcessing": True,
        "postFuncBody": "return value || \"\";",
    }


def chart_key(name, label, units, decimals, color, template):
    settings = copy.deepcopy(
        template["config"]["datasources"][0]["dataKeys"][0]["settings"]
    )
    settings["type"] = "line"
    return {
        "name": name,
        "type": "timeseries",
        "label": label,
        "color": color,
        "settings": settings,
        "_hash": round(0.3 + len(name) / 100.0, 6),
        "aggregationType": None,
        "units": units,
        "decimals": decimals,
        "funcBody": None,
        "usePostProcessing": None,
        "postFuncBody": None,
    }


def open_state_action(name, target_state_id, set_entity_id, action_id):
    return {
        "name": name,
        "icon": "more_horiz",
        "useShowWidgetActionFunction": None,
        "showWidgetActionFunction": "return true;",
        "type": "openDashboardState",
        "targetDashboardStateId": target_state_id,
        "setEntityId": set_entity_id,
        "stateEntityParamName": None,
        "openRightLayout": False,
        "openInSeparateDialog": False,
        "openInPopover": False,
        "id": action_id,
    }


def build_dashboard(profile, title, default_state_entity=None):
    alias_all = uid(f"alias:{profile}:all")
    alias_selected = uid("alias:selected")

    table_template = load_template("entities_table_widget.json")
    map_template = load_template("map_widget.json")
    chart_template = load_template("time_series_chart_widget.json")

    widgets = {}
    main_layout = {}
    detail_layout = {}

    # -----------------------------
    # Tabla de entidades
    # -----------------------------
    table_id = uid("widget:entities_table")
    table = copy.deepcopy(table_template)
    table["id"] = table_id
    table["sizeX"] = 10
    table["sizeY"] = 8
    table["config"]["title"] = title
    table["config"]["settings"].update({
        "enableSearch": True,
        "displayPagination": True,
        "defaultPageSize": 10,
        "defaultSortOrder": "entityName",
        "displayEntityName": True,
        "displayEntityType": False,
        "entitiesTitle": title,
        "displayEntityLabel": False,
        "entityNameColumnTitle": "Inversor",
    })
    table["config"]["datasources"] = [{
        "type": "entity",
        "name": None,
        "entityAliasId": alias_all,
        "dataKeys": [
            table_key(name, label, units, decimals, color, index)
            for index, (name, label, units, decimals, color) in enumerate(TABLE_KEYS)
        ],
    }]
    table["config"]["actions"] = {
        "rowClick": [
            open_state_action(
                "Ver detalle",
                STATE_DETAIL,
                True,
                uid("action:table:detail"),
            )
        ]
    }
    table["config"]["timewindow"] = latest_window()
    table["config"]["useDashboardTimewindow"] = False
    table["config"]["displayTimewindow"] = False
    table["config"]["titleIcon"] = "solar_power"
    widgets[table_id] = table
    main_layout[table_id] = {
        "sizeX": 10,
        "sizeY": 8,
        "row": 0,
        "col": 14,
        "mobileOrder": 2,
        "mobileHeight": 6,
    }

    # -----------------------------
    # Mapa
    # -----------------------------
    map_id = uid("widget:map")
    map_widget = copy.deepcopy(map_template)
    map_widget["id"] = map_id
    map_widget["sizeX"] = 14
    map_widget["sizeY"] = 8
    map_widget["config"]["title"] = "Mapa de inversores"
    map_widget["config"]["showTitle"] = True
    map_widget["config"]["useDashboardTimewindow"] = False
    map_widget["config"]["timewindow"] = latest_window()
    map_widget["config"]["actions"] = {}

    marker = map_widget["config"]["settings"]["markers"][0]
    marker["dsEntityAliasId"] = alias_all
    marker["additionalDataKeys"] = [
        map_key(name, label, units, decimals, color, index)
        for index, (name, label, units, decimals, color) in enumerate([
            ("dc_pwr", "Potencia DC", "W", 1, "#2196F3"),
            ("ac_pwr", "Potencia AC", "W", 1, "#E91E63"),
            ("ac_energy_wh", "Energía AC", "Wh", 2, "#4CAF50"),
            ("running", "En marcha", "", 0, "#2E7D32"),
        ])
    ]
    marker["label"] = {
        "show": True,
        "type": "function",
        "pattern": "${entityName}",
        "patternFunction": (
            "return '<span style=\"border: solid #2E7D32; border-radius: 10px; "
            "color: #2E7D32; background-color: #fff; padding: 3px 5px; "
            "font-size: 13px; position: relative; bottom: 6px;\">' + "
            "'${entityLabel}' + '</span>';"
        ),
    }
    marker["tooltip"] = {
        "show": True,
        "trigger": "click",
        "autoclose": True,
        "type": "pattern",
        "pattern": (
            "<b>${entityName}</b><br/><br/>"
            "<b>Potencia DC:</b> ${dc_pwr:1} W<br/>"
            "<b>Potencia AC:</b> ${ac_pwr:1} W<br/>"
            "<b>Energía AC:</b> ${ac_energy_wh:2} Wh<br/>"
            "<b>En marcha:</b> ${running:0}<br/><br/>"
            "<link-act name=\"detalle\">Ver detalle del inversor</link-act>"
        ),
        "offsetX": 0,
        "offsetY": -1,
        "patternFunction": None,
        "tagActions": [
            {
                "name": "detalle",
                "type": "openDashboardState",
                "targetDashboardStateId": STATE_DETAIL,
                "setEntityId": True,
                "stateEntityParamName": None,
                "openRightLayout": False,
                "openInSeparateDialog": False,
                "openInPopover": False,
            }
        ],
    }
    marker["click"] = {"type": "doNothing"}
    marker["markerType"] = "icon"
    marker["markerShape"] = {
        "shape": "markerShape1",
        "size": 34,
        "color": {"type": "constant", "color": "#2E7D32"},
    }
    marker["markerIcon"] = {
        "size": 44,
        "color": {"type": "constant", "color": "#2E7D32"},
        "iconContainer": "iconContainer1",
        "icon": "solar_power",
    }
    marker["xKey"] = {
        "name": "latitude",
        "label": "latitude",
        "type": "attribute",
        "settings": {},
        "color": "#2196f3",
    }
    marker["yKey"] = {
        "name": "longitude",
        "label": "longitude",
        "type": "attribute",
        "settings": {},
        "color": "#2196f3",
    }
    map_widget["config"]["settings"]["fitMapBounds"] = True
    map_widget["config"]["settings"]["defaultZoomLevel"] = 6
    map_widget["config"]["settings"]["useDefaultCenterPosition"] = False

    widgets[map_id] = map_widget
    main_layout[map_id] = {
        "sizeX": 14,
        "sizeY": 8,
        "row": 0,
        "col": 0,
        "mobileOrder": 1,
        "mobileHeight": 6,
    }

    # -----------------------------
    # Gráficos de detalle
    # -----------------------------
    for index, (name, label, units, decimals, color) in enumerate(CHART_KEYS):
        chart_id = uid(f"widget:chart:{name}")
        chart = copy.deepcopy(chart_template)
        chart["id"] = chart_id
        chart["sizeX"] = 8 if name != "ac_energy_wh" else 24
        chart["sizeY"] = 6
        chart["config"]["title"] = label
        chart["config"]["useDashboardTimewindow"] = True
        chart["config"]["actions"] = {}

        if name == "dc_v":
            chart["config"]["actions"] = {
                "headerButton": [
                    {
                        "name": "Volver",
                        "icon": "arrow_back",
                        "type": "openDashboardState",
                        "targetDashboardStateId": STATE_MAIN,
                        "setEntityId": False,
                        "id": uid("action:back"),
                    }
                ]
            }

        chart["config"]["datasources"] = [{
            "type": "entity",
            "name": "",
            "entityAliasId": alias_selected,
            "dataKeys": [
                chart_key(name, label, units, decimals, color, chart_template)
            ],
        }]
        widgets[chart_id] = chart

        if name == "ac_energy_wh":
            row, col = 12, 0
        else:
            row = 0 if index < 3 else 6
            col = (index % 3) * 8

        detail_layout[chart_id] = {
            "sizeX": chart["sizeX"],
            "sizeY": 6,
            "row": row,
            "col": col,
            "mobileOrder": index + 1,
            "mobileHeight": 5,
        }

    grid_settings = {
        "backgroundColor": "#f5f5f5",
        "color": "rgba(0,0,0,0.870588)",
        "columns": 24,
        "backgroundSizeMode": "100%",
        "autoFillHeight": True,
        "mobileAutoFillHeight": False,
        "mobileRowHeight": 70,
        "margin": 10,
        "outerMargin": True,
        "layoutType": "default",
    }

    states = {
        STATE_MAIN: {
            "name": title,
            "root": True,
            "layouts": {
                "main": {
                    "widgets": main_layout,
                    "gridSettings": copy.deepcopy(grid_settings),
                }
            },
        },
        STATE_DETAIL: {
            "name": "Detalle ${entityName}",
            "root": False,
            "layouts": {
                "main": {
                    "widgets": detail_layout,
                    "gridSettings": copy.deepcopy(grid_settings),
                }
            },
        },
    }

    aliases = {
        alias_all: {
            "id": alias_all,
            "alias": "Inversores IP4000",
            "filter": {
                "type": "deviceType",
                "resolveMultiple": True,
                "deviceNameFilter": "",
                "deviceTypes": [profile],
            },
        },
        alias_selected: {
            "id": alias_selected,
            "alias": "Inversor seleccionado",
            "filter": {
                "type": "stateEntity",
                "resolveMultiple": False,
                "stateEntityParamName": None,
                "defaultStateEntity": default_state_entity,
            },
        },
    }

    dashboard_timewindow = {
        "displayValue": "",
        "selectedTab": 1,
        "hideAggregation": False,
        "hideAggInterval": False,
        "realtime": {
            "interval": 1000,
            "timewindowMs": 60000,
        },
        "history": {
            "historyType": 0,
            "interval": 1000,
            "timewindowMs": 86400000,
            "fixedTimewindow": {
                "startTimeMs": 0,
                "endTimeMs": 0,
            },
        },
        "aggregation": {
            "type": "AVG",
            "limit": 25000,
        },
    }

    settings = {
        "stateControllerId": "entity",
        "showTitle": False,
        "showDashboardsSelect": True,
        "showEntitiesSelect": True,
        "showDashboardTimewindow": True,
        "showDashboardExport": True,
        "toolbarAlwaysOpen": True,
        "titleColor": "rgba(0,0,0,0.870588)",
        "showDashboardLogo": False,
        "dashboardLogoUrl": None,
        "hideToolbar": False,
        "showFilters": True,
        "showUpdateDashboardImage": True,
        "dashboardCss": "",
    }

    return {
        "title": title,
        "name": title,
        "image": None,
        "mobileHide": False,
        "mobileOrder": None,
        "configuration": {
            "widgets": widgets,
            "states": states,
            "entityAliases": aliases,
            "timewindow": dashboard_timewindow,
            "settings": settings,
            "filters": {},
        },
        "resources": [],
    }


class ThingsBoard:
    def __init__(self, base_url, token):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({
            "Accept": "application/json",
            "X-Authorization": f"Bearer {token}",
        })

    def request(self, method, path, **kwargs):
        response = self.session.request(
            method,
            f"{self.base_url}{path}",
            timeout=30,
            **kwargs,
        )
        if not response.ok:
            body = response.text[:1000]
            raise RuntimeError(
                f"{method} {path} -> HTTP {response.status_code}: {body}"
            )
        if not response.content:
            return None
        return response.json()

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)

    def paged(self, path, params=None):
        page = 0
        items = []
        params = dict(params or {})

        while True:
            data = self.get(
                path,
                params={**params, "pageSize": 100, "page": page},
            )
            items.extend(data.get("data", []))
            if not data.get("hasNext"):
                return items
            page += 1


def login(base_url, username, password):
    response = requests.post(
        f"{base_url.rstrip('/')}/api/auth/login",
        json={"username": username, "password": password},
        timeout=30,
    )
    if not response.ok:
        raise RuntimeError(
            f"Login falló: HTTP {response.status_code}: {response.text[:500]}"
        )
    return response.json()["token"]


def get_profile(api, profile_name):
    profiles = api.paged(
        "/api/deviceProfiles",
        {"textSearch": profile_name},
    )
    for profile in profiles:
        if profile.get("name") == profile_name:
            return profile
    raise RuntimeError(
        f"No existe el perfil de dispositivo '{profile_name}'"
    )


def get_devices(api, profile_name):
    return api.paged(
        "/api/tenant/devices",
        {"type": profile_name, "sortProperty": "name", "sortOrder": "ASC"},
    )


def get_device_by_name(api, device_name):
    return api.get(
        "/api/tenant/devices",
        params={"deviceName": device_name},
    )


def assign_device_profile(api, device_name, profile):
    device = get_device_by_name(api, device_name)
    device_id = device["id"]["id"]
    full_device = api.get(f"/api/device/{device_id}")
    full_device["type"] = profile["name"]
    full_device["deviceProfileId"] = {
        "entityType": "DEVICE_PROFILE",
        "id": profile["id"]["id"],
    }
    saved = api.post("/api/device", json=full_device)
    print(
        f"Dispositivo asignado al perfil {profile['name']}: "
        f"{saved['name']} ({saved['id']['id']})"
    )
    return saved


def get_latest_telemetry(api, device_id, keys):
    return api.get(
        f"/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries",
        params={
            "keys": ",".join(keys),
            "useStrictDataTypes": "true",
        },
    )


def get_server_attributes(api, device_id, keys):
    data = api.get(
        f"/api/plugins/telemetry/DEVICE/{device_id}/values/attributes/SERVER_SCOPE",
        params={"keys": ",".join(keys)},
    )
    return {item["key"]: item.get("value") for item in data}


def set_server_attributes(api, device_id, values):
    api.post(
        f"/api/plugins/telemetry/DEVICE/{device_id}/SERVER_SCOPE",
        json=values,
    )


def load_coordinates(path):
    coordinates = {}
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        required = {"deviceName", "latitude", "longitude"}
        if not required.issubset(reader.fieldnames or []):
            raise RuntimeError(
                "El CSV debe tener columnas deviceName,latitude,longitude"
            )
        for row in reader:
            name = row["deviceName"].strip()
            if not name:
                continue
            coordinates[name] = (
                float(row["latitude"]),
                float(row["longitude"]),
            )
    return coordinates


def find_dashboard(api, title):
    dashboards = api.paged(
        "/api/tenant/dashboards",
        {"textSearch": title, "sortProperty": "title", "sortOrder": "ASC"},
    )
    for dashboard in dashboards:
        if dashboard.get("title") == title:
            return dashboard
    return None


def save_dashboard(api, dashboard, existing):
    payload = copy.deepcopy(dashboard)

    if existing:
        dashboard_id = existing["id"]["id"]
        existing_full = api.get(f"/api/dashboard/{dashboard_id}")
        payload = existing_full
        payload["title"] = dashboard["title"]
        payload["name"] = dashboard["name"]
        payload["configuration"] = dashboard["configuration"]
        payload["resources"] = dashboard["resources"]

    return api.post("/api/dashboard", json=payload)


def main():
    parser = argparse.ArgumentParser(
        description="Genera y sube el dashboard de inversores IP4000"
    )
    parser.add_argument("--url", default=os.getenv("TB_URL", DEFAULT_URL))
    parser.add_argument("--profile", default=DEFAULT_PROFILE)
    parser.add_argument("--title", default=DEFAULT_TITLE)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--coordinates")
    parser.add_argument(
        "--assign-device",
        action="append",
        default=[],
        metavar="NOMBRE",
        help="asigna el dispositivo indicado al perfil antes de cargar",
    )
    parser.add_argument(
        "--generate-only",
        action="store_true",
        help="solo genera el JSON, sin conectar a ThingsBoard",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="valida la instancia y genera el JSON, pero no sube el dashboard",
    )
    args = parser.parse_args()

    dashboard = build_dashboard(args.profile, args.title)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w") as f:
        json.dump(dashboard, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Dashboard generado: {output}")

    if args.generate_only:
        return 0

    token = os.getenv("TB_TOKEN")
    username = os.getenv("TB_USERNAME")
    password = os.getenv("TB_PASSWORD")

    if not token:
        if not username or not password:
            print(
                "ERROR: define TB_TOKEN, o TB_USERNAME y TB_PASSWORD",
                file=sys.stderr,
            )
            return 1
        print("Obteniendo token de ThingsBoard...")
        token = login(args.url, username, password)

    if token.lower().startswith("bearer "):
        token = token.split(" ", 1)[1]

    api = ThingsBoard(args.url, token)

    profile = get_profile(api, args.profile)

    for device_name in args.assign_device:
        assign_device_profile(api, device_name, profile)

    devices = get_devices(api, args.profile)

    print(f"Perfil: {profile['name']} ({profile['id']['id']})")
    print(f"Inversores encontrados: {len(devices)}")

    if not devices:
        print(
            f"ERROR: no hay dispositivos con el perfil '{args.profile}'",
            file=sys.stderr,
        )
        return 1

    # Permite abrir el estado de detalle directamente, sin pasar por el mapa
    # o la tabla, mostrando el primer inversor como entidad por defecto.
    dashboard = build_dashboard(args.profile, args.title, devices[0]["id"])
    with open(output, "w") as f:
        json.dump(dashboard, f, indent=2, ensure_ascii=False)
        f.write("\n")

    coordinates = {}
    if args.coordinates:
        coordinates = load_coordinates(args.coordinates)

    missing_coordinates = []
    missing_telemetry = {}

    for device in devices:
        device_id = device["id"]["id"]
        name = device["name"]

        latest = get_latest_telemetry(api, device_id, PROFILE_KEYS)
        missing = [key for key in PROFILE_KEYS if key not in latest]
        if missing:
            missing_telemetry[name] = missing

        if args.coordinates:
            if name not in coordinates:
                print(f"AVISO: {name} no está en el CSV de coordenadas")
                missing_coordinates.append(name)
            else:
                latitude, longitude = coordinates[name]
                set_server_attributes(
                    api,
                    device_id,
                    {"latitude": latitude, "longitude": longitude},
                )
                print(f"Coordenadas actualizadas: {name}")
        else:
            attrs = get_server_attributes(
                api, device_id, ["latitude", "longitude"]
            )
            if "latitude" not in attrs or "longitude" not in attrs:
                missing_coordinates.append(name)

    if missing_telemetry:
        print("\nAVISO: telemetría faltante:")
        for name, missing in missing_telemetry.items():
            print(f"  {name}: {', '.join(missing)}")

    if missing_coordinates:
        print("\nAVISO: sin latitude/longitude:")
        for name in missing_coordinates:
            print(f"  {name}")
        print(
            "El mapa no mostrará esos inversores hasta aprovisionar coordenadas."
        )

    if args.dry_run:
        print("Dry-run: no se ha subido el dashboard.")
        return 0

    existing = find_dashboard(api, args.title)
    saved = save_dashboard(api, dashboard, existing)
    dashboard_id = saved["id"]["id"]
    action = "actualizado" if existing else "creado"

    print(f"\nDashboard {action}: {args.title}")
    print(f"ID: {dashboard_id}")
    print(f"URL: {args.url.rstrip('/')}/dashboards/{dashboard_id}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
