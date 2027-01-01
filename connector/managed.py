"""One-shot, opt-in calibration in a dedicated receiver. No physical commands."""

import hashlib
from http.client import HTTPConnection, HTTPSConnection, HTTPException
import json
import logging
import os
from pathlib import Path
import socket
import sys
import time

import reference_scope

if __package__:
    from . import calibrate
else:
    import calibrate


FOLDER = Path("/app/references/calibration")
SOCKET = "/app/pair/review.sock"
LIMIT = 12_000_000
FAILURES = (OSError, ValueError, TypeError, KeyError, HTTPException, RecursionError, OverflowError)


def probe(path):
    site = reference_scope.origin("MOONRAKER_URL")
    connection = HTTPSConnection if site.scheme == "https" else HTTPConnection
    client = connection(site.hostname, site.port, timeout=3)
    try:
        client.request("GET", path)
        with client.getresponse() as response:
            data = response.read(65537)
            if response.status != 200 or len(data) > 65536:
                raise ValueError("Printer unavailable")
            return json.loads(data)["result"]
    finally:
        client.close()


def verify_target(binding):
    info = probe("/printer/info")
    if info["state"] != "ready" or binding != reference_scope.binding(info["hostname"]):
        raise ValueError("Printer mismatch")
    state = probe(
        "/printer/objects/query?print_stats&idle_timeout&pause_resume&virtual_sdcard&webhooks"
    )["status"]
    if (
        state["webhooks"]["state"] != "ready"
        or state["print_stats"]["state"] not in ("standby", "complete", "cancelled")
        or state["idle_timeout"]["state"] not in ("Idle", "Ready")
        or state["pause_resume"]["is_paused"] is not False
        or state["virtual_sdcard"]["is_active"] is not False
    ):
        raise ValueError("Printer busy")


def references():
    scope = reference_scope.binding(os.environ["STUDIO_PRINTER_HOSTNAME"])
    if calibrate.regular(FOLDER / "binding", 64) != scope.encode():
        raise ValueError("Incorrect calibration target")
    first = calibrate.regular(FOLDER / "empty.jpg", 4194304)
    chain = calibrate.regular(FOLDER / "chain.rgb", 216 * 80 * 3)
    primary = hashlib.sha256(first).hexdigest()
    alternate = hashlib.sha256(chain).hexdigest()
    expected = f"V3C_SHA={primary}\nV64_SHA={alternate}\n"
    if (
        len(chain) != 216 * 80 * 3
        or calibrate.regular(FOLDER / "checksums.env", 200) != expected.encode()
    ):
        raise ValueError("Calibration integrity check failed")
    return FOLDER, primary, alternate


def ready():
    try:
        references()
        return True
    except FAILURES:
        return False


def install(data):
    if len(data) > LIMIT or FOLDER.exists():
        raise ValueError("Invalid request or existing references")
    message = json.loads(data)
    if message["binding"] != reference_scope.binding(os.environ["STUDIO_PRINTER_HOSTNAME"]):
        raise ValueError("Incorrect calibration target")
    first, second, image = calibrate.decode_pair(message["pair"])
    if not first.startswith(b"\xff\xd8") or not second.startswith(b"\xff\xd8"):
        raise ValueError("Live JPEGs required")
    chain = image.crop((360, 0, 576, 80)).tobytes()
    verify_target(message["binding"])
    if not 0 <= time.monotonic() - message["issued"] < 15:
        raise ValueError("Expired review")
    calibrate.publish(first, chain, folder=FOLDER, binding=message["binding"])


def receive(connection):
    try:
        with connection.makefile("rb") as stream:
            install(stream.read(LIMIT + 1))
    except FAILURES:
        connection.sendall(b"rejected")
        return
    connection.sendall(b"installed")


def run():
    os.umask(0o077)
    while not FOLDER.exists():
        try:
            with socket.socket(socket.AF_UNIX) as connection:
                connection.settimeout(8)
                connection.connect(SOCKET)
                receive(connection)
        except OSError:
            logging.debug("Reference receiver unavailable. Checking installation state.")
        if not FOLDER.exists():
            time.sleep(1)
    references()


def main(args):
    if args == ["ready"]:
        result = ready()
        print("true" if result else "waiting")
        return 0 if result else 1
    if args != ["receive"]:
        raise ValueError("Expected ready or receive")
    run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
