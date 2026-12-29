"""Read-only Moonraker queries and response formatting, independent of MCP registration."""

from urllib.parse import quote, urlencode

CHAMBER_OBJECTS = [
    "heater_generic chamber",
    "temperature_sensor Chamber_Thermal_Protection_Sensor",
    "fan_generic chamber_circulation_fan",
    "fan_generic auxiliary_cooling_fan",
    "chamber_fan chamber_fan",
]

FILAMENT_OBJECTS = [
    "filament_switch_sensor fila",
    "filament_motion_sensor box_motion_sensor",
    "hall_filament_width_sensor",
    "box_extras",
    "multi_color_controller",
    "box_stepper slot0",
    "box_stepper slot1",
    "box_stepper slot2",
    "box_stepper slot3",
    "aht20_f heater_box1",
    "heater_generic heater_box1",
    "temperature_sensor heater_temp_a_box1",
    "temperature_sensor heater_temp_b_box1",
]


async def query_objects(get, names):
    available = set((await get("/printer/objects/list"))["objects"])

    selected = [n for n in names if n in available]

    if not selected:
        return {"status": {}, "missing_objects": names}

    query = "&".join(quote(n, safe="") for n in selected)
    result = await get("/printer/objects/query?" + query)

    result["missing_objects"] = [n for n in names if n not in result.get("status", {})]

    return result


def storage(disk):
    return {
        "total_bytes": disk["total"],
        "used_bytes": disk["used"],
        "free_bytes": disk["free"],
        "free_gb": round(disk["free"] / 1e9, 2),
        "used_percent": round(disk["used"] / disk["total"] * 100, 2),
    }


def page(files, limit, offset):
    limit = max(1, min(limit, 100))
    offset = max(0, offset)

    files = sorted(files, key=lambda x: x.get("modified", 0), reverse=True)

    return {"total_files": len(files), "offset": offset, "files": files[offset : offset + limit]}


def metadata_path(filename):
    return "/server/files/metadata?" + urlencode({"filename": filename})
