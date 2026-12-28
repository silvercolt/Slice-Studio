import os

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

import guard89
import tracking67 as tracking

PRINTER_URL = os.environ["MOONRAKER_URL"].rstrip("/")

mcp = FastMCP("QIDI Plus4", host="127.0.0.1", port=8000, stateless_http=True, json_response=True)

READ_ONLY = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)


async def moonraker_get(path):
    async with httpx.AsyncClient(timeout=10, follow_redirects=False, trust_env=False) as client:
        response = await client.get(PRINTER_URL + path)
        response.raise_for_status()
        return response.json()["result"]


@mcp.tool(annotations=READ_ONLY)
async def get_server_info() -> dict:
    """Retrieve Moonraker connectivity and health information."""
    return await moonraker_get("/server/info")


@mcp.tool(annotations=READ_ONLY)
async def get_printer_info() -> dict:
    """Retrieve Klipper firmware and printer readiness."""
    return await moonraker_get("/printer/info")


@mcp.tool(annotations=READ_ONLY)
async def get_printer_status() -> dict:
    """Retrieve live temperatures, print progress and printer status."""
    return await moonraker_get(
        "/printer/objects/query?extruder&heater_bed&print_stats&virtual_sdcard&webhooks"
    )


@mcp.tool(annotations=READ_ONLY)
async def get_print_history() -> dict:
    """Retrieve recent print job history."""
    return await moonraker_get("/server/history/list?limit=20&order=desc")


# QIDI MCP V2 MONITORING

from typing import Literal
from urllib.parse import quote, urlencode

from mcp.server.fastmcp import Image

CAMERA_BASE = os.environ["CAMERA_BASE"].rstrip("/")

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


async def query_objects(names):
    available = set((await moonraker_get("/printer/objects/list"))["objects"])

    selected = [n for n in names if n in available]

    if not selected:
        return {"status": {}, "missing_objects": names}

    query = "&".join(quote(n, safe="") for n in selected)
    result = await moonraker_get("/printer/objects/query?" + query)

    result["missing_objects"] = [n for n in names if n not in result.get("status", {})]

    return result


@mcp.tool(annotations=READ_ONLY)
async def get_chamber_status() -> dict:
    """Retrieve chamber temperatures, heater targets and fan status."""
    return await query_objects(CHAMBER_OBJECTS)


@mcp.tool(annotations=READ_ONLY)
async def get_filament_status() -> dict:
    """Retrieve QIDI Box, filament sensors and environmental telemetry."""
    return await query_objects(FILAMENT_OBJECTS)


@mcp.tool(annotations=READ_ONLY)
async def get_printer_storage() -> dict:
    """Retrieve printer storage capacity and available space."""
    result = await moonraker_get("/server/files/directory?path=gcodes")

    disk = result["disk_usage"]

    return {
        "total_bytes": disk["total"],
        "used_bytes": disk["used"],
        "free_bytes": disk["free"],
        "free_gb": round(disk["free"] / 1e9, 2),
        "used_percent": round(disk["used"] / disk["total"] * 100, 2),
    }


@mcp.tool(annotations=READ_ONLY)
async def list_print_files(limit: int = 50, offset: int = 0) -> dict:
    """List stored G-code files, newest first."""
    limit = max(1, min(limit, 100))
    offset = max(0, offset)

    files = await moonraker_get("/server/files/list?root=gcodes")

    files = sorted(files, key=lambda x: x.get("modified", 0), reverse=True)

    return {"total_files": len(files), "offset": offset, "files": files[offset : offset + limit]}


@mcp.tool(annotations=READ_ONLY)
async def get_file_metadata(filename: str) -> dict:
    """Retrieve slicer settings and estimates for a stored G-code file."""
    if (
        not filename.lower().endswith(".gcode")
        or "\\" in filename
        or any(part in ("", ".", "..") for part in filename.split("/"))
    ):
        raise ValueError("Invalid relative G-code filename")

    return await moonraker_get("/server/files/metadata?" + urlencode({"filename": filename}))


@mcp.tool(annotations=READ_ONLY)
async def get_camera_snapshot(camera: Literal["Default", "front"] = "Default") -> Image:
    """Retrieve a current image from a configured printer camera."""
    paths = {"Default": "/webcam/?action=snapshot", "front": "/webcam2/?action=snapshot"}

    data = bytearray()

    async with httpx.AsyncClient(timeout=10, follow_redirects=False, trust_env=False) as client:
        async with client.stream("GET", CAMERA_BASE + paths[camera]) as response:
            response.raise_for_status()

            async for chunk in response.aiter_bytes():
                data.extend(chunk)
                if len(data) > 4 * 1024 * 1024:
                    raise ValueError("Camera image exceeds size limit")

    if data.startswith(b"\xff\xd8"):
        return Image(data=bytes(data), format="jpeg")

    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return Image(data=bytes(data), format="png")

    raise ValueError("Camera did not return a valid image")


@mcp.tool(annotations=READ_ONLY)
async def get_print_diagnostics() -> dict:
    """Retrieve consolidated printer health and sensor diagnostics."""
    server = await moonraker_get("/server/info")
    printer = await moonraker_get("/printer/info")

    telemetry = await query_objects(
        [
            "extruder",
            "heater_bed",
            "print_stats",
            "virtual_sdcard",
            "webhooks",
            "system_stats",
            "temperature_sensor GD32",
            "pause_resume",
            "controller_fan board_fan",
        ]
        + CHAMBER_OBJECTS
        + FILAMENT_OBJECTS
    )

    return {
        "printer_state": printer.get("state"),
        "klipper_connected": server.get("klippy_connected"),
        "warnings": server.get("warnings", []),
        "failed_components": server.get("failed_components", []),
        "telemetry": telemetry,
    }


# QIDI MCP V3A FILE WORKFLOW
import hashlib
import re
import stat
import uuid
from pathlib import Path

V3_STAGE = Path(os.environ.get("QIDI_STAGING_DIR", "/staging"))
V3_MAX_BYTES = 128 * 1024 * 1024
V3_RESERVE_BYTES = 16 * 1024 * 1024
V3_UPLOAD = ToolAnnotations(
    readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
)


def v3_stage_name(name: str) -> str:
    # No arbitrary host paths, URL fetches, nested paths or hidden files.
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,119}\.gcode", name, re.I):
        raise ValueError("Use a staged .gcode basename (letters, digits, spaces, _, -, .).")
    return name


def v3_printer_name(name: str) -> str:
    if (
        not name
        or not name.lower().endswith(".gcode")
        or len(name) > 512
        or "\\" in name
        or any(ord(c) < 32 or ord(c) == 127 for c in name)
        or any(p in ("", ".", "..") for p in name.split("/"))
    ):
        raise ValueError("Use the relative G-code path returned by list_print_files.")
    return name


def v3_open_staged(name: str):
    name = v3_stage_name(name)
    # Refuse symlinks, directories, devices and FIFOs; keep the file descriptor
    # open from checksum through transfer, rather than reopening its path.
    dfd = os.open(V3_STAGE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
    finally:
        os.close(dfd)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= V3_MAX_BYTES:
            raise ValueError("Staged input must be a nonempty regular file no larger than 128 MiB.")
        return os.fdopen(fd, "rb"), info.st_size
    except BaseException:
        os.close(fd)
        raise


async def v3_disk() -> dict:
    return (await moonraker_get("/server/files/directory?path=gcodes"))["disk_usage"]


async def v3_metadata(filename: str) -> dict:
    filename = v3_printer_name(filename)
    return await moonraker_get("/server/files/metadata?" + urlencode({"filename": filename}))


async def v3_preflight() -> dict:
    server = await moonraker_get("/server/info")
    printer = await moonraker_get("/printer/info")
    reply = await query_objects(
        [
            "webhooks",
            "print_stats",
            "virtual_sdcard",
            "pause_resume",
            "extruder",
            "heater_bed",
            "heater_generic chamber",
            "filament_switch_sensor fila",
            "filament_motion_sensor box_motion_sensor",
        ]
    )
    s = reply.get("status", {})
    state = s.get("print_stats", {}).get("state")
    active = s.get("virtual_sdcard", {}).get("is_active")
    paused = s.get("pause_resume", {}).get("is_paused")
    disk = await v3_disk()
    blockers, cautions = [], []
    if server.get("klippy_connected") is not True or server.get("klippy_state") != "ready":
        blockers.append("Moonraker/Klipper is not ready.")
    if printer.get("state") != "ready" or s.get("webhooks", {}).get("state") != "ready":
        blockers.append("Printer readiness not confirmed.")
    if (
        state not in ("standby", "complete", "cancelled")
        or active is not False
        or paused is not False
    ):
        blockers.append("Printer is active, paused, in an error state, or idle status is unknown.")
    if server.get("failed_components"):
        blockers.append("Moonraker reports failed components.")
    if disk.get("free", 0) < V3_RESERVE_BYTES:
        blockers.append("Insufficient free printer storage.")
    if server.get("warnings"):
        cautions.append("Moonraker warnings require review.")
    for key in ("filament_switch_sensor fila", "filament_motion_sensor box_motion_sensor"):
        sensor = s.get(key, {})
        if sensor.get("enabled") is not True:
            cautions.append(f"{key}: monitoring disabled or unconfirmed.")
        elif sensor.get("filament_detected") is not True:
            cautions.append(f"{key}: filament not detected; verify feed path and selected source.")
    return {
        "idle_and_connected": not blockers,
        "software_blockers": blockers,
        "cautions": cautions,
        "printer_state": printer.get("state"),
        "print_state": state,
        "active": active,
        "paused": paused,
        "free_bytes": disk.get("free"),
        "telemetry": s,
        "moonraker_warnings": server.get("warnings", []),
        "missing_objects": reply.get("missing_objects", []),
    }


def v3_metadata_summary(filename: str, meta: dict) -> dict:
    fields = (
        "size",
        "slicer",
        "slicer_version",
        "estimated_time",
        "object_height",
        "nozzle_diameter",
        "layer_height",
        "first_layer_height",
        "filament_type",
        "filament_name",
        "filament_total",
        "filament_weight_total",
        "used_extruders",
        "first_layer_extr_temp",
        "first_layer_bed_temp",
    )
    return {"filename": filename, **{k: meta.get(k) for k in fields}}


@mcp.tool(annotations=READ_ONLY)
async def list_staged_files() -> dict:
    """List eligible G-code files placed in the dedicated Slice Studio staging folder by the user."""
    files = []
    for p in V3_STAGE.iterdir():
        try:
            v3_stage_name(p.name)
            s = p.lstat()
            if stat.S_ISREG(s.st_mode) and 0 < s.st_size <= V3_MAX_BYTES:
                files.append({"filename": p.name, "size_bytes": s.st_size, "modified": s.st_mtime})
        except (ValueError, FileNotFoundError):
            continue
    files.sort(key=lambda f: f["modified"], reverse=True)
    return {"total_files": len(files), "files": files[:100], "max_bytes_per_file": V3_MAX_BYTES}


@mcp.tool(annotations=V3_UPLOAD)
async def upload_print_file(filename: str) -> dict:
    """Upload a user-staged, slicer-exported .gcode file to a new unique printer filename. Never starts or queues a print. Ask before uploading. No URLs, base64, arbitrary file paths, overwrites or G-code generation."""
    return await upload_checked66(filename)


async def upload_checked66(filename, expected=None):
    filename = v3_stage_name(filename)
    readiness = await v3_preflight()
    if not readiness["idle_and_connected"]:
        raise ValueError("Upload blocked: " + "; ".join(readiness["software_blockers"]))
    f, size = v3_open_staged(filename)
    with f:
        if readiness["free_bytes"] < size + V3_RESERVE_BYTES:
            raise ValueError("Not enough printer storage to upload this file safely.")
        sha = hashlib.sha256()
        actual = 0
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            actual += len(chunk)
            if actual > V3_MAX_BYTES or b"\x00" in chunk:
                raise ValueError("Input exceeds the size limit or contains binary NUL bytes.")
            sha.update(chunk)
        if actual != size:
            raise ValueError("Staged file changed while reading; finish copying it and retry.")
        digest = sha.hexdigest()
        if expected is not None and digest != expected:
            raise ValueError("The staged file has changed. Inspect the current slice.")
        f.seek(0)
        # The read-only slicer index assigns clean, unique names. Never overwrite.
        tracking.confirm(filename, digest)
        registration = tracking.record(filename) or {}
        if "tools89" in registration:
            guard89.check_code(f.read(), registration["tools89"])
        else:
            for line in f:
                if re.match(rb"(?i)^\s*T0*[1-9]\d*\b", line) or re.match(
                    rb"(?i)^\s*TOOL_CHANGE_START\b", line
                ):
                    raise ValueError(
                        "Multicolor uploads require a registered Slice Studio tool map."
                    )
        f.seek(0)
        label_match = re.search(
            rb"(?m)^; Model label: ([A-Za-z0-9][A-Za-z0-9-]{0,55})\r?$", f.read(1024)
        )
        f.seek(0)
        label_prefix = (
            label_match[1].decode("ascii") + "__"
            if label_match and filename.startswith("plus4-s")
            else ""
        )
        target = f"{label_prefix}mcp-{uuid.uuid4().hex}-{filename}"
        if tracking.record(filename):
            target = filename
            await v42_check(filename)
        remote = await moonraker_get("/server/files/list?root=gcodes")
        if any(str(x.get("path", "")).casefold() == target.casefold() for x in remote):
            raise ValueError("Destination already exists; refusing to overwrite.")
        if "tools89" in registration:
            if tracking.record(filename) != registration:
                raise ValueError("Tool registration changed during review.")
            await v42_check(filename)
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(180, connect=5), follow_redirects=False, trust_env=False
        ) as client:
            response = await client.post(
                PRINTER_URL + "/server/files/upload",
                data={"root": "gcodes", "print": "false", "checksum": digest},
                files={"file": (target, f, "application/octet-stream")},
            )
            response.raise_for_status()
            uploaded = response.json()
    result = uploaded.get("result", uploaded)
    item = result.get("item", {})
    if (
        item.get("path") != target
        or item.get("size") != size
        or item.get("root") != "gcodes"
        or result.get("print_started") is not False
        or result.get("print_queued") is not False
    ):
        return {
            "verified": False,
            "expected_path": target,
            "response": result,
            "message": "Upload response was unexpected. Inspect printer status and files before retrying.",
        }
    return {
        "verified": True,
        "filename": target,
        "size_bytes": size,
        "sha256": digest,
        "print_started": False,
        "print_queued": False,
        "next_step": "Inspect metadata and perform physical preflight; no print was requested.",
    }


@mcp.tool(annotations=READ_ONLY)
async def validate_print_file(filename: str) -> dict:
    """Check existence and available slicer metadata for a stored G-code path. This is a metadata review, not full G-code or physical safety validation."""
    filename = v3_printer_name(filename)
    files = await moonraker_get("/server/files/list?root=gcodes")
    item = next((x for x in files if x.get("path") == filename), None)
    if item is None:
        return {"filename": filename, "exists": False, "metadata_available": False}
    meta = await v3_metadata(filename)
    summary = v3_metadata_summary(filename, meta)
    required = ("slicer", "estimated_time", "nozzle_diameter", "layer_height", "filament_type")
    missing = [k for k in required if summary.get(k) is None or summary.get(k) == ""]
    cautions = []
    if meta.get("size") is not None and meta["size"] != item.get("size"):
        cautions.append("Metadata size differs from file listing; investigate before printing.")
    if missing:
        cautions.append("Metadata missing or still being generated; retry metadata lookup.")
    assigned = None
    entry = tracking.record(filename.removeprefix(".cache/"))
    if entry and entry.get("tools89"):
        try:
            assigned = await v42_check(filename)
        except (ValueError, KeyError, TypeError) as exc:
            cautions.append("Filament check: " + str(exc))
    return {
        "exists": True,
        "metadata_available": bool(meta),
        "verified_tools": assigned,
        "metadata_fields_missing": missing,
        "cautions": cautions,
        "metadata": summary,
        "file_size_bytes": item.get("size"),
        "gcode_safety_verified": False,
        "manual_review_required": [
            "Confirm model and toolpath in QIDI Studio preview",
            "Confirm exact printer/nozzle, material and slot mapping, temperatures and build volume",
        ],
    }


@mcp.tool(annotations=READ_ONLY)
async def check_print_readiness(filename: str | None = None) -> dict:
    """Inspect printer idle state, sensors, storage and optional stored-file metadata. Does not approve or start printing. Physical confirmation is always required."""
    result = await v3_preflight()
    result["plate_check"] = await check_build_plate()
    if not result["plate_check"]["matches_reference"]:
        result["software_blockers"].append(result["plate_check"]["blocker"])
    if filename is not None:
        result["file_review"] = await validate_print_file(filename)
        try:
            tools = await v42_check(filename)
            if tools:
                result["verified_tools"] = tools
        except (ValueError, KeyError, TypeError) as exc:
            result["software_blockers"].append("Filament check: " + str(exc))
        if not result["file_review"].get("exists"):
            result["software_blockers"].append("Requested file not found.")
    result["software_preflight_passed"] = not result["software_blockers"]
    result["physical_readiness_verified"] = False
    result["manual_checks_required"] = [
        "Physically confirm a clean, correctly seated build plate and unobstructed printer.",
        "Confirm installed nozzle, loaded filament and correct source/slot; review slicer profile.",
        "Review G-code preview and any warnings; supervise start and initial layers.",
        "Explicitly approve any later print start; this tool never authorizes motion or heating.",
    ]
    return result


@mcp.tool(annotations=READ_ONLY)
async def get_print_estimate(filename: str) -> dict:
    """Retrieve the slicer estimate for a stored G-code file. No print is started; actual time and usage can differ."""
    filename = v3_printer_name(filename)
    meta = await v3_metadata(filename)
    seconds = meta.get("estimated_time")
    return {
        "filename": filename,
        "estimated_seconds": seconds,
        "estimated_minutes": round(seconds / 60, 1)
        if isinstance(seconds, (int, float)) and seconds >= 0
        else None,
        "filament_length_mm": meta.get("filament_total"),
        "filament_weight_g": meta.get("filament_weight_total"),
        "filament_type": meta.get("filament_type"),
        "slicer": meta.get("slicer"),
        "note": "Estimates from slicer metadata, not measured usage.",
    }


# END QIDI MCP V3A FILE WORKFLOW


# QIDI MCP V3B CONTROL
import argparse as v3b_argparse
import asyncio as v3b_asyncio
import contextlib as v3b_contextlib
import fcntl as v3b_fcntl
import json as v3b_json
import sys as v3b_sys
import tempfile as v3b_tempfile
import time as v3b_time
from io import BytesIO
from urllib.parse import quote as v3b_quote

# QIDI V3C: comparison only. Physical inspection is mandatory.
from PIL import Image as PlateImage
from PIL import ImageChops, ImageFilter, ImageStat

V3C_REF = Path("/app/empty.jpg")
V3C_SHA = os.environ["V3C_SHA"]


def v3c_decode(raw):
    if not 1000 <= len(raw) <= 4194304:
        raise ValueError("Invalid frame size")
    with PlateImage.open(BytesIO(raw), formats=["JPEG", "PNG"]) as im:
        if im.size != (640, 480):
            raise ValueError("Camera resolution changed")
        rgb = im.convert("RGB")
        if ImageStat.Stat(rgb.convert("L")).stddev[0] < 22:
            raise ValueError("Insufficient camera contrast")
        return rgb.filter(ImageFilter.GaussianBlur(1))


V64_RECT = (360, 0, 576, 80)
V64_SHA = os.environ["V64_SHA"]
V64_CHAIN = Path("/app/chain.rgb")


def v64_refs(ref):
    raw = V64_CHAIN.read_bytes()
    if hashlib.sha256(raw).hexdigest() != V64_SHA:
        raise ValueError("Cable-chain reference integrity failed. Do not start.")
    alternate = ref.copy()
    alternate.paste(PlateImage.frombytes("RGB", (216, 80), raw), V64_RECT)
    return {"original": ref, "parked": alternate}


def v64_score(ref, frame):
    channels = ImageChops.difference(ref, frame).split()
    diff = ImageChops.lighter(ImageChops.lighter(*channels[:2]), channels[2])
    mean = ImageStat.Stat(diff).mean[0]
    peak = diff.resize((80, 60), PlateImage.Resampling.BOX).getextrema()[1]
    changed = sum(diff.histogram()[28:])
    # Entire lower view, including the exposed edges. An extra 4px scale
    # catches narrow high-contrast objects the full-frame 8px check can miss.
    lower = diff.crop((0, 224, 640, 480))
    fine = lower.resize((160, 64), PlateImage.Resampling.BOX).getextrema()[1]
    bed_changed = sum(lower.histogram()[28:])
    bed_peak = lower.resize((80, 32), PlateImage.Resampling.BOX).getextrema()[1]
    if fine > 32 or bed_peak > 32 or bed_changed > 900:
        raise ValueError(
            "Lower camera view changed. Inspect the entire bed and remove parts and debris. Do not start."
        )
    if mean > 7 or peak > 32 or changed > 900:
        return None
    return dict(
        mean_delta=round(mean, 2),
        peak_tile=peak,
        changed_pixels=changed,
        lower_peak_4px=fine,
        lower_changed_pixels=bed_changed,
    )


def v64_match(ref, frames):
    if len(frames) != 2:
        raise ValueError("Two fresh frames required.")
    for pose, reference in v64_refs(ref).items():
        scores = [v64_score(reference, f) for f in frames]
        if all(scores):
            return pose, scores
    raise ValueError(
        "Camera scene does not match either calibrated view. Inspect the plate, toolhead, lighting and camera. Do not start."
    )


async def v3c_frame():
    async with httpx.AsyncClient(timeout=5, trust_env=False, follow_redirects=False) as client:
        async with client.stream(
            "GET",
            CAMERA_BASE + "/webcam/",
            params={"action": "snapshot", "v3c": uuid.uuid4().hex},
            headers={"Cache-Control": "no-cache, no-store"},
        ) as r:
            r.raise_for_status()
            if int(r.headers.get("Age", "0")) != 0:
                raise ValueError("Cached camera frame")
            data = bytearray()
            async for part in r.aiter_bytes():
                data.extend(part)
                if len(data) > 4194304:
                    raise ValueError("Oversized frame")
            return bytes(data)


PLATE74 = Path("/app/plate74")


def reference74():
    raw = V3C_REF.read_bytes()
    if hashlib.sha256(raw).hexdigest() != V3C_SHA:
        raise ValueError("Calibration integrity check failed")
    pointer = PLATE74 / "current"
    if not pointer.exists():
        return V3C_SHA, raw
    key = pointer.read_text().strip()
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("Invalid calibration index")
    raw = (PLATE74 / key).read_bytes()
    if hashlib.sha256(raw).hexdigest() != key:
        raise ValueError("Saved reference integrity check failed")
    return key, raw


async def v3c_inspect():
    key, raw = reference74()
    ref = v3c_decode(raw)
    a = await v3c_frame()
    await v3b_asyncio.sleep(0.65)
    b = await v3c_frame()
    if a == b or raw in (a, b):
        raise ValueError("Duplicate camera frames. Verify live feed.")
    pose, scores = v64_match(ref, [v3c_decode(x) for x in (a, b)])
    return {
        "matches_reference": True,
        "reference_sha256": key,
        "frame_sha256": [hashlib.sha256(x).hexdigest() for x in (a, b)],
        "scores": scores,
        "chain_pose": pose,
        "chain_sha256": V64_SHA,
        "version": "6.4",
    }


@mcp.tool(annotations=READ_ONLY)
async def check_build_plate() -> dict:
    """Compare two fresh snapshots with the calibrated empty plate. Never authorizes printing. Inspect hidden areas and confirm clear, seated plate in person."""
    try:
        result = await v3b_asyncio.wait_for(v3c_inspect(), timeout=12)
    except Exception as exc:
        result = {
            "matches_reference": False,
            "blocker": str(exc)
            if type(exc) is ValueError
            else "Reference or live camera unavailable: " + type(exc).__name__,
        }
    result["physical_inspection_required"] = True
    return result


async def v3c_require(previous=None):
    current = await check_build_plate()
    if current.get("matches_reference") is not True:
        raise ValueError("Print blocked: " + current.get("blocker", "Camera check failed"))
    if previous is not None:
        if (
            previous.get("reference_sha256") != current["reference_sha256"]
            or previous.get("chain_sha256") != current["chain_sha256"]
            or previous.get("chain_pose") != current["chain_pose"]
            or len(previous.get("frame_sha256", [])) != 2
            or set(previous["frame_sha256"]).intersection(current["frame_sha256"])
        ):
            raise ValueError("Changed calibration or repeated frames. Inspect and re-arm.")
    return current


V3B_TTL = 300
V3B_DIR = Path("/run/slice-studio/approvals")
V3B_LOCK = v3b_asyncio.Lock()
V3B_ACTION = ToolAnnotations(
    readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True
)


@v3b_contextlib.contextmanager
def v3b_local_lock():
    # No MCP tool can create an approval. Only an interactive local docker exec
    # can arm the server. Keep approvals private to the container runtime UID.
    V3B_DIR.mkdir(mode=0o700, exist_ok=True)
    info = V3B_DIR.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.geteuid()
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise ValueError("Unsafe approval directory permissions; inspect locally.")
    fd = os.open(V3B_DIR / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        v3b_fcntl.flock(fd, v3b_fcntl.LOCK_EX)
        yield V3B_DIR / "approval.json"
    finally:
        os.close(fd)


def v3b_read_grant(action, filename):
    with v3b_local_lock() as p:
        if not p.is_file():
            raise ValueError("No local approval. Arm this exact action on Slice Studio first.")
        grant = v3b_json.loads(p.read_text())
        if grant.get("action") != action or grant.get("filename") != filename:
            raise ValueError("Local approval does not match this action and filename.")
        if not v3b_time.time() < grant.get("expires", 0):
            p.unlink()
            raise ValueError("Local approval expired. Arm again after physical checks.")
        return grant


def v3b_consume_grant(grant):
    with v3b_local_lock() as p:
        if not p.is_file() or v3b_json.loads(p.read_text()) != grant:
            raise ValueError("Approval changed or was already used. Re-arm locally.")
        if not v3b_time.time() < grant.get("expires", 0):
            p.unlink()
            raise ValueError("Local approval expired. Re-arm locally.")
        # Consume before issuing the physical operation; never automatically retry.
        p.unlink()


def v3b_store_grant(grant):
    with v3b_local_lock() as p:
        fd, tmp = v3b_tempfile.mkstemp(prefix=".approval-", dir=V3B_DIR)
        try:
            with os.fdopen(fd, "w", encoding="ascii") as f:
                v3b_json.dump(grant, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, p)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)


async def v3b_fingerprint(filename):
    filename = v3_printer_name(filename)

    async def item():
        rows = await moonraker_get("/server/files/list?root=gcodes")
        row = next((r for r in rows if r.get("path") == filename), None)
        if not row or not isinstance(row.get("size"), int) or not 0 < row["size"] <= V3_MAX_BYTES:
            raise ValueError("File absent, empty or exceeds the 128 MiB verification limit.")
        return {"size": row["size"], "modified": row.get("modified")}

    before = await item()
    sha, count = hashlib.sha256(), 0
    async with v3b_asyncio.timeout(90):
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(30, connect=5), follow_redirects=False, trust_env=False
        ) as client:
            async with client.stream(
                "GET", PRINTER_URL + "/server/files/gcodes/" + v3b_quote(filename, safe="/")
            ) as response:
                response.raise_for_status()
                async for data in response.aiter_bytes():
                    count += len(data)
                    if count > before["size"] or b"\x00" in data:
                        raise ValueError("Unexpected file content or size; refusing operation.")
                    sha.update(data)
    if count != before["size"] or await item() != before:
        raise ValueError("File changed during verification; review and re-arm.")
    tracking.confirm(filename.removeprefix(".cache/"), sha.hexdigest())
    return {"sha256": sha.hexdigest(), **before}


async def v3b_job():
    info = await moonraker_get("/server/info")
    reply = await query_objects(["webhooks", "print_stats", "virtual_sdcard", "pause_resume"])
    s = reply.get("status", {})
    p = s.get("print_stats", {})
    sd = s.get("virtual_sdcard", {})
    paused = s.get("pause_resume", {}).get("is_paused")
    if (
        info.get("klippy_connected") is not True
        or info.get("klippy_state") != "ready"
        or s.get("webhooks", {}).get("state") != "ready"
        or reply.get("missing_objects")
        or type(paused) is not bool
        or type(sd.get("is_active")) is not bool
    ):
        raise ValueError("Printer state is not confirmed; use the local dashboard.")
    return {
        "filename": p.get("filename"),
        "state": p.get("state"),
        "paused": paused,
        "active": sd["is_active"],
        "file_position": sd.get("file_position"),
        "file_size": sd.get("file_size"),
        "warnings": info.get("warnings", []),
        "failed_components": info.get("failed_components", []),
    }


def v3b_check_job(job, action, filename):
    if job.get("filename") != filename:
        raise ValueError("Requested filename does not match current print job.")
    printing = job["state"] == "printing" and job["active"] and not job["paused"]
    paused = job["state"] == "paused" and job["paused"]
    if action == "pause" and not printing:
        raise ValueError("No matching active, unpaused job.")
    if action == "resume" and not paused:
        raise ValueError("No matching paused job.")
    if action == "cancel" and not (printing or paused):
        raise ValueError("No matching active or paused job.")
    if action == "resume" and (job["warnings"] or job["failed_components"]):
        raise ValueError("Printer warnings or failed components require local review.")


async def v3b_check_filament():
    r = await query_objects(
        ["filament_switch_sensor fila", "filament_motion_sensor box_motion_sensor"]
    )
    for name, s in r.get("status", {}).items():
        if s.get("enabled") is True and s.get("filament_detected") is not True:
            raise ValueError("Enabled sensor does not detect filament: " + name)


async def v42_check(filename):
    bare = re.sub(r"^[A-Za-z0-9][A-Za-z0-9-]{0,55}__(?=mcp-[0-9a-f]{32}-plus4-s)", "", filename)
    base = bare.split("-", 2)[-1]
    entry = tracking.record(filename.removeprefix(".cache/"))
    if entry and "tools89" in entry:
        tools = entry["tools89"]
        names = ["save_variables", "box_extras"] + [
            "box_stepper slot" + str(t["slot"] - 1) for t in tools
        ]
        state = (await query_objects(names))["status"]
        guard89.mapping(tools, state)
        if any(
            state["save_variables"]["variables"].get("slot" + str(t["slot"] - 1)) == 2
            for t in tools
        ):
            guard89.mapping(tools, (await query_objects(names))["status"])
        return tools
    if entry:
        base = entry["identity"]
    if not base.startswith("plus4-s"):
        return None
    match = re.fullmatch(
        r"plus4-s([1-4])-v([01])-f(6|7|39)-c([1-9]|1[0-9]|2[0-4])-[0-9a-f]{32}\.gcode", base
    )
    if not match:
        raise ValueError("Invalid Box job identifier")
    slot, vendor, filament, color = map(int, match.groups())
    await check_box_profile80(slot, vendor, filament, color)
    return None


async def check_box_profile80(slot, vendor, filament, color, loaded=False):
    i = slot - 1
    state = (await query_objects(["save_variables", "box_extras"]))["status"]
    values = state["save_variables"]["variables"]
    expected = {
        "value_t0": f"slot{i}",
        "enable_box": 1,
        f"slot{i}": 1,
        f"vendor_slot{i}": vendor,
        f"filament_slot{i}": filament,
        f"color_slot{i}": color,
    }
    box = state["box_extras"]
    if loaded and values.get(f"slot{i}") != 2:
        raise ValueError("Replacement spool is no longer loaded.")
    if box.get("box_button_state") != 0:
        raise ValueError("Wait for the Box to finish changing filament.")
    if values.get(f"slot{i}") == 2:
        target = f"slot{i}"
        motor = "box_stepper " + target
        live = (await query_objects([motor, "box_extras"]))["status"]
        for sample in (box, live["box_extras"]):
            if (
                sample.get("loaded_slot") != target
                or sample.get("last_load_slot") != target
                or sample.get("box_button_state") != 0
                or sample.get("b_endstop_state") != 0
                or live.get(motor, {}).get("runout_button") != 0
            ):
                raise ValueError("Loaded spool and live filament sensors disagree. Check the Box.")
        expected[target] = 2
    if state["box_extras"]["boxes"][0]["is_online"] != 1 or any(
        values.get(k) != v for k, v in expected.items()
    ):
        raise ValueError(
            f"Box offline or spool metadata/T0 mismatch. Verify slot {slot} and re-arm."
        )

    if filament == 6:
        # The saved Generic PLA-Wood profile and the live Box catalog use different IDs.
        # Match both. A wood-colored basic PLA or a stale RFID assignment is insufficient.
        records = state["box_extras"]["boxes"][0].get("filament_info") or []
        current = [x for x in records if x.get("index") == i]
        if vendor != 0 or color != 21 or len(current) != 1:
            raise ValueError("Check the OVV3D Walnut slot and swatch.")
        live = current[0]
        if (
            live.get("filament_id") != "QFA16"
            or live.get("filament_type") != "PLA"
            or live.get("color_rgb_str") != ["#6E3812"]
            or live.get("info_from_rfid") != 0
        ):
            raise ValueError("Live Box entry differs from the configured Walnut profile.")
        if not (190 <= live.get("min_temp", 999) <= 195 <= live.get("max_temp", 0)):
            raise ValueError("Box wood entry does not include the 195 C preset.")


async def v3b_start_checks(filename):
    if "__mcp-" in filename and not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9-]{0,55}__mcp-[0-9a-f]{32}-plus4-s[0-9a-z-]+\.gcode", filename
    ):
        raise ValueError("Invalid labelled Box job")
    await v42_check(filename)
    # Require either registered, hash-bound uploads or the legacy upload format.
    if not tracking.record(filename) and not re.fullmatch(
        r"(?:[A-Za-z0-9][A-Za-z0-9-]{0,55}__)?mcp-[0-9a-f]{32}-[A-Za-z0-9][A-Za-z0-9 _.-]{0,119}\.gcode",
        filename,
        re.I,
    ):
        raise ValueError("Start requires a uniquely named V3A-uploaded G-code file.")
    p = await v3_preflight()
    if not p["idle_and_connected"] or p.get("moonraker_warnings") or p.get("missing_objects"):
        raise ValueError(
            "Software preflight blocked: " + "; ".join(p["software_blockers"] + p["cautions"])
        )
    await v3b_check_filament()
    review = await validate_print_file(filename)
    if (
        not review.get("exists")
        or not review.get("metadata_available")
        or review.get("metadata_fields_missing")
        or review.get("cautions")
    ):
        raise ValueError("Slicer metadata absent, incomplete or inconsistent; review locally.")
    if str(review["metadata"].get("slicer", "")).replace(" ", "").lower() != "qidistudio":
        raise ValueError("Initial release requires a QIDI Studio-sliced file.")
    return {"metadata": review["metadata"], "cautions": p["cautions"]}


async def v3b_post(action, filename):
    # Explicit allowlist, no general G-code or arbitrary API execution.
    endpoints = {
        "start": "/printer/print/start",
        "pause": "/printer/print/pause",
        "resume": "/printer/print/resume",
        "cancel": "/printer/print/cancel",
    }
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(30, connect=5), follow_redirects=False, trust_env=False
        ) as client:
            response = await client.post(
                PRINTER_URL + endpoints[action],
                params={"filename": filename} if action == "start" else None,
            )
            response.raise_for_status()
            result = response.json().get("result")
        if result != "ok":
            raise ValueError("Unexpected Moonraker response")
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "action": action,
            "filename": filename,
            "accepted": None,
            "message": "Outcome unconfirmed. Check printer status locally; do not retry automatically.",
            "error": type(exc).__name__,
        }
    try:
        job = await v3b_job()
    except Exception:
        job = None
    return {
        "action": action,
        "filename": filename,
        "accepted": True,
        "observed_job": job,
        "message": "Moonraker accepted the request; verify actual printer state.",
    }


@mcp.tool(annotations=V3B_ACTION)
async def start_print(filename: str) -> dict:
    """Start the exact approved V3A-uploaded file. Requires explicit user approval in chat AND a one-use local Slice Studio approval after physical inspection. Never start unattended or retry an uncertain request."""
    return await guarded_start67(filename)


async def guarded_start67(filename, local_nonce=None):
    filename = v3_printer_name(filename)
    async with V3B_LOCK:
        grant = v3b_read_grant("start", filename)
        if local_nonce is not None and (
            grant.get("source") != "dashboard" or grant["nonce"] != local_nonce
        ):
            raise ValueError("Local approval changed. Review this file again.")
        if local_nonce is None and grant.get("direct67"):
            raise ValueError("Local button approval is reserved for its original request.")
        await v3b_start_checks(filename)
        if await v3b_fingerprint(filename) != grant["fingerprint"]:
            raise ValueError("File differs from local approval; review and re-arm.")
        await v3b_start_checks(filename)
        try:
            await v3c_require(grant.get("plate") or {})
            await v42_check(filename)
        except Exception:
            v3b_consume_grant(grant)
            raise
        v3b_consume_grant(grant)
        return await v3b_post("start", filename)


@mcp.tool(annotations=V3B_ACTION)
async def pause_print(filename: str) -> dict:
    """Pause the exact currently printing file. Ask for explicit user approval first. Verify state; never retry an uncertain request."""
    filename = v3_printer_name(filename)
    async with V3B_LOCK:
        v3b_check_job(await v3b_job(), "pause", filename)
        return await v3b_post("pause", filename)


@mcp.tool(annotations=V3B_ACTION)
async def resume_print(filename: str) -> dict:
    """Resume the exact paused job. Requires explicit user approval in chat AND one-use local Slice Studio approval after physical inspection. Never resume unattended."""
    filename = v3_printer_name(filename)
    async with V3B_LOCK:
        grant = v3b_read_grant("resume", filename)
        v3b_check_job(await v3b_job(), "resume", filename)
        await v3b_check_filament()
        if await v3b_fingerprint(filename) != grant["fingerprint"]:
            raise ValueError("File differs from local approval; review and re-arm.")
        job = await v3b_job()
        v3b_check_job(job, "resume", filename)
        if [job["file_position"], job["file_size"]] != grant.get("position"):
            raise ValueError("Paused job position changed; re-arm locally.")
        await v42_check(filename.removeprefix(".cache/"))
        v3b_consume_grant(grant)
        return await v3b_post("resume", filename)


@mcp.tool(annotations=V3B_ACTION)
async def cancel_print(filename: str) -> dict:
    """Cancel the exact currently active or paused job. Ask for explicit user approval first. Not an emergency stop; use local controls for an emergency."""
    filename = v3_printer_name(filename)
    async with V3B_LOCK:
        v3b_check_job(await v3b_job(), "cancel", filename)
        return await v3b_post("cancel", filename)


async def v3b_local_cli():
    parser = v3b_argparse.ArgumentParser(
        description="Local, one-use print approval; never starts printing."
    )
    parser.add_argument("command", choices=["approve", "revoke"])
    parser.add_argument("action", nargs="?", choices=["start", "resume"])
    parser.add_argument("filename", nargs="?")
    parser.add_argument("--sha256", help="Optional expected checksum from the approved upload")
    a = parser.parse_args()
    if a.command == "revoke":
        with v3b_local_lock() as p:
            p.unlink(missing_ok=True)
        print("Local approval revoked.")
        return
    if not a.action or not a.filename or not v3b_sys.stdin.isatty():
        parser.error("approve requires action, filename and an interactive local terminal")
    filename = v3_printer_name(a.filename)
    if a.action == "start":
        review = await v3b_start_checks(filename)
        print(v3b_json.dumps(review, indent=2))
        position = None
    else:
        job = await v3b_job()
        v3b_check_job(job, "resume", filename)
        await v3b_check_filament()
        position = [job["file_position"], job["file_size"]]
        if any(type(x) is not int or x < 0 for x in position):
            raise ValueError("Paused job position not confirmed.")
        print(v3b_json.dumps(job, indent=2))
    fingerprint = await v3b_fingerprint(filename)
    if a.sha256 and a.sha256.lower() != fingerprint["sha256"]:
        raise ValueError("Expected upload checksum does not match remote file.")
    print("File:", filename, "\nSHA-256:", fingerprint["sha256"])
    print(
        "Physically inspect and confirm: clear/seated bed for start or safe paused job for resume;"
    )
    print("correct nozzle, actual material and slot, reviewed toolpath and temperatures;")
    print("filament sensor cautions addressed; stay at printer to supervise. Do not arm if unsafe.")
    phrase = "ARM " + a.action.upper()
    if (
        await v3b_asyncio.to_thread(input, "Type " + phrase + " to authorize once for 5 minutes: ")
        != phrase
    ):
        print("Not armed. Existing approval, if any, is unchanged; use revoke to clear it.")
        return
    plate = await v3c_require() if a.action == "start" else None
    if a.action == "start":
        await v42_check(filename)
    v3b_store_grant(
        {
            "plate": plate,
            "action": a.action,
            "filename": filename,
            "fingerprint": fingerprint,
            "position": position,
            "expires": v3b_time.time() + V3B_TTL,
            "nonce": uuid.uuid4().hex,
        }
    )
    print("Armed for one matching request within 5 minutes. No printer action performed.")
    print("Explicitly approve the matching action in ChatGPT; supervise in person.")


# END QIDI MCP V3B CONTROL

if __name__ == "__main__":
    if len(v3b_sys.argv) > 1:
        v3b_asyncio.run(v3b_local_cli())
        raise SystemExit(0)
    mcp.run(transport="streamable-http")
