"""Validation shared by the Slice Studio dashboard and the Plus4 connector."""

import hashlib
import json
import re


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def schema(tools):
    need(type(tools) is list and 2 <= len(tools) <= 4, "Missing multicolor tool assignments.")
    used = set()
    for i, t in enumerate(tools):
        need(
            isinstance(t, dict)
            and all(
                type(t.get(k)) is int
                for k in ("tool", "slot", "vendor", "filament", "color", "nozzle", "purge")
            ),
            f"Invalid T{i} metadata.",
        )
        need(
            t["tool"] == i and 1 <= t["slot"] <= 4 and t["slot"] not in used,
            "Use distinct physical slots for consecutive tools.",
        )
        used.add(t["slot"])
        need(
            t["vendor"] in (0, 1)
            and t["filament"] == 7
            and 1 <= t["color"] <= 24
            and re.fullmatch("#[a-fA-F0-9]{6}", str(t.get("rgb")))
            and 190 <= t["nozzle"] <= 230
            and t["purge"] == 240,
            f"Invalid PLA Basic profile for T{i}.",
        )
    return tools


def prefix(tools, sha):
    raw = json.dumps([schema(tools), sha], sort_keys=True, separators=(",", ":")).encode()
    return "MC89-" + hashlib.sha256(raw).hexdigest()[:16] + "-"


def mapping(tools, raw, allow_mismatch=False):
    schema(tools)
    try:
        v = raw["save_variables"]["variables"]
        box = raw["box_extras"]
        b = box["boxes"][0]
        need(
            v.get("enable_box") == 1 and b.get("is_online") == 1,
            "Enable the QIDI Box and check the connection.",
        )
        need(box.get("box_button_state") == 0, "Wait for the Box to finish changing filament.")
        errors = []
        seen = []
        for i, t in enumerate(tools):
            s = t["slot"]
            idx = s - 1
            target = "slot" + str(idx)
            label = f"T{i} / slot {s}"
            need(
                b.get("box_inserted_" + str(idx)) == 1 and v.get(target) in (1, 2),
                label + " is empty or unavailable.",
            )
            if v[target] == 2:
                need(
                    box.get("loaded_slot") == target
                    and box.get("last_load_slot") == target
                    and box.get("b_endstop_state") == 0
                    and raw.get("box_stepper " + target, {}).get("runout_button") == 0,
                    label + " loaded filament sensors disagree.",
                )
            for k in ("vendor", "filament", "color"):
                need(
                    v.get(k + "_" + target) == t[k],
                    label + " " + k + " differs from the saved slice.",
                )
            entries = [x for x in b["filament_info"] if x.get("index") == idx]
            need(len(entries) == 1, label + " needs a live spool record.")
            e = entries[0]
            need(
                e.get("filament_type") == "PLA"
                and e.get("filament_id") in ("QFA00", "QFA90")
                and e.get("color_rgb_str") == [t["rgb"]],
                label + " live material or swatch differs.",
            )
            need(
                e["min_temp"] <= t["nozzle"] <= t["purge"] <= e["max_temp"],
                label + " temperature range does not cover printing and purging.",
            )
            actual = v.get(f"value_t{i}")
            seen.append(actual)
            if actual != target:
                errors.append(f"T{i} → slot {s}")
        if not allow_mismatch:
            need(not errors, "Box mapping required: " + ", ".join(errors))
        return seen
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError("Incomplete Box telemetry. Refresh and check the feeders.") from exc


def check_code(raw, tools):
    schema(tools)
    need(len(raw) <= 128 * 1024**2 and b"\x00" not in raw, "Invalid G-code size or format.")
    config = {}
    for k, v in re.findall(rb"(?m)^; ([a-z_]+) = ([^\r\n]*)", raw):
        config.setdefault(k.decode(), []).append(v.decode("utf-8", "replace"))
    temps = ",".join(str(t["nozzle"]) for t in tools)
    bed = ",".join("60" for t in tools)
    wanted = dict(
        nozzle_temperature=temps,
        nozzle_temperature_initial_layer=temps,
        textured_plate_temp=bed,
        textured_plate_temp_initial_layer=bed,
        filament_colour=";".join(t["rgb"] for t in tools),
        filament_vendor=";".join("QIDI" if t["vendor"] else "Generic" for t in tools),
        filament_type=";".join("PLA" for t in tools),
        nozzle_temperature_range_high=",".join("240" for t in tools),
        nozzle_diameter="0.4",
        printer_model="X-Plus 4",
        enable_prime_tower="1",
    )
    for k, v in wanted.items():
        need(config.get(k) == [v], "G-code and tool manifest differ: " + k)
    used = set()
    cur = None
    pending = None
    for token in re.findall(rb"(?im)^[ \t]*(T\d+|TOOL_CHANGE_START|PRINT_START)\b([^\r\n;]*)", raw):
        cmd, args = token[0].upper(), token[1].strip()
        if cmd == b"PRINT_START":
            need(re.search(rb"\bEXTRUDER=0\b", args) and cur is None, "Unexpected first tool.")
        elif cmd == b"TOOL_CHANGE_START":
            match = re.fullmatch(rb"F=(\d+) T=(\d+)", args)
            need(
                match and int(match[1]) == cur and pending is None, "Tool change sequence differs."
            )
            pending = int(match[2])
        else:
            i = int(cmd[1:])
            need(
                not args and i < len(tools) and (i == 0 if cur is None else i == pending),
                "Unexpected tool command.",
            )
            used.add(i)
            cur = i
            pending = None
    need(used == set(range(len(tools))) and pending is None, "Tool list differs from the slice.")
