"""Operator-only, read-only Core preflight followed by one bounded Compose launch."""

import argparse
from datetime import datetime, timezone
from contextlib import contextmanager
from ipaddress import ip_address, ip_network
import json
import os
from pathlib import Path
import re
import ssl
import stat
import subprocess

from cryptography import x509
from cryptography.exceptions import InvalidSignature

import component_catalog
from dashboard import identity, inventory
import execution
import reference_scope
from tools.layout import DATA, regular

ROOT = Path(__file__).resolve().parents[1]
WORKERS = Path("/var/opt/slice-execution")
REQUIRED = (
    "STUDIO_PRINTER_ID",
    "STUDIO_FLEET_FILE",
    "STUDIO_FLEET_STATUS_ROOT",
    "STUDIO_ENGINE_SOCKET",
    "STUDIO_ENGINE_ID",
    "STUDIO_ENGINE_GID",
    "STUDIO_CERT",
    "STUDIO_KEY",
    "STUDIO_NETWORK",
    "MOONRAKER_URL",
    "CAMERA_BASE",
)
OPTIONAL = ("STUDIO_USER", "STUDIO_EMAIL", "STUDIO_VISION")
ERRORS = (
    OSError,
    ValueError,
    KeyError,
    TypeError,
    InvalidSignature,
    subprocess.SubprocessError,
    x509.ExtensionNotFound,
    x509.DuplicateExtension,
)


def require(condition):
    if not condition:
        raise ValueError("Unmet Core prerequisite")


def profile(path):
    """Accept literal values only. Never source shell code or pass through Docker overrides."""
    info = regular(path.absolute()).stat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid())
    require(not info.st_mode & 0o077 and info.st_size <= 16384)
    fields = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        require(key in REQUIRED + OPTIONAL and key not in fields)
        require(re.fullmatch(r"[A-Za-z0-9_./:@%+-]+", value))
        fields[key] = value
    return fields


def check_identity(root, device):
    path = identity.location(root)
    if path.exists():
        require(identity.read(path) == device)
    else:
        require(not any((root / "jobs").glob("*/report.json")))


def select(env):
    device = env["STUDIO_PRINTER_ID"]
    rows = inventory.load(regular(Path(env["STUDIO_FLEET_FILE"])))
    (selected,) = [item for item in rows if item["id"] == device]
    require(selected["revision"] < 10**18)
    env.update(
        STUDIO_HOST=selected["origin"].removeprefix("https://"),
        STUDIO_BINDING_REVISION=str(selected["revision"]),
        STUDIO_PRINTER_HOSTNAME=selected["hostname"],
    )


def origins(env):
    printer = reference_scope.origin("MOONRAKER_URL", env)
    camera = reference_scope.origin("CAMERA_BASE", env)
    require(printer.hostname == camera.hostname)


def credentials(env):
    cert = regular(Path(env["STUDIO_CERT"]))
    key = regular(Path(env["STUDIO_KEY"]))
    require(key.is_file() and not key.stat().st_mode & 0o007 and cert.is_file())
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(cert, key, password=lambda: "")
    certificate = x509.load_pem_x509_certificate(cert.read_bytes())
    require(
        certificate.not_valid_before_utc
        <= datetime.now(timezone.utc)
        < certificate.not_valid_after_utc
    )
    host = env["STUDIO_HOST"].split(":")[0]
    try:
        subject = x509.IPAddress(ip_address(host))
    except ValueError:
        subject = x509.DNSName(host)
    require(
        subject in certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    )


def directory(path, *, writable=True):
    require(regular(path).is_dir())
    mode = os.R_OK | os.X_OK
    require(os.access(path, mode | os.W_OK if writable else mode))


def workspace(env):
    runtime = Path(env["STUDIO_EXECUTION"])
    for name in ("work", "pair"):
        folder = runtime / name
        directory(folder)
        info = folder.stat()
        require(info.st_gid == int(env["STUDIO_ENGINE_GID"]))
        require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o2710)
    directory(runtime / "staging")
    for name in ("references", "plate74"):
        folder = regular(runtime / name)
        require(folder.is_dir() and stat.S_IMODE(folder.stat().st_mode) == 0o700)
        require(folder.stat().st_uid == int(Path(env["STUDIO_ENGINE_SOCKET"]).parent.name))


def socket_group(env):
    path = env["STUDIO_ENGINE_SOCKET"]
    match = re.fullmatch(r"/run/user/([1-9][0-9]+)/docker\.sock", path)
    require(match and int(match[1]) != os.getuid())
    require(re.fullmatch(r"[1-9][0-9]{0,8}", env["STUDIO_ENGINE_GID"]))
    info = regular(Path(path)).stat()
    require(stat.S_ISSOCK(info.st_mode) and info.st_uid == int(match[1]))
    require(info.st_gid > 0 and info.st_mode & 0o020)
    env["STUDIO_SOCKET_GID"] = str(info.st_gid)


def docker(env, *args, worker=False):
    socket = env["STUDIO_ENGINE_SOCKET"] if worker else "/var/run/docker.sock"
    prefix = ["--host", "unix://" + socket]
    return subprocess.run(
        ["docker", *prefix, *args],
        check=True,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    ).stdout.strip()


def compose(env, *args):
    return docker(
        env,
        "compose",
        "--env-file",
        os.devnull,
        "-f",
        "compose.yaml",
        "-f",
        "compose.fleet.yaml",
        "-f",
        "compose.core.yaml",
        "--profile",
        "printer",
        *args,
    )


def verify_engine(env):
    socket_group(env)
    info = docker(env, "info", "--format", "{{json .}}", worker=True)
    execution.validate(json.loads(info), env["STUDIO_ENGINE_ID"])


def available(env, expected, worker):
    if expected != "disabled":
        require(
            docker(env, "image", "inspect", "--format", "{{.Id}}", expected, worker=worker)
            == expected
        )


def check_binding(env, values):
    for key in (
        "STUDIO_PRINTER_ID",
        "STUDIO_BINDING_REVISION",
        "STUDIO_PRINTER_HOSTNAME",
        "MOONRAKER_URL",
        "CAMERA_BASE",
        "STUDIO_MANAGED_CALIBRATION",
    ):
        require(values.get(key) == env[key])


def check_worker(env, worker, name, image):
    device = env["STUDIO_PRINTER_ID"]
    data = docker(env, "container", "inspect", "--format", "{{json .}}", name, worker=worker)
    detail = json.loads(data)
    variables = dict(item.split("=", 1) for item in detail["Config"]["Env"])
    if name != "qidi-mcp-" + device:
        # Unscoped integrations require an explicit migration. Never guess their owner.
        require(name != "qidi-mcp")
        other = reference_scope.origin("MOONRAKER_URL", variables)
        require(other.hostname != reference_scope.origin("MOONRAKER_URL", env).hostname)
        require(
            variables.get("STUDIO_PRINTER_HOSTNAME", "").lower() != env["STUDIO_PRINTER_HOSTNAME"]
        )
        return
    require(worker and detail["Image"] == image)
    labels = detail["Config"]["Labels"]
    require(labels["com.docker.compose.project"] == "slice-workers-" + device)
    require(labels["com.docker.compose.service"] == "connector")
    check_binding(env, variables)


def connectors(env, images):
    for worker in (False, True):
        names = docker(env, "container", "ls", "-a", "--format", "{{.Names}}", worker=worker)
        for name in names.splitlines():
            if name == "qidi-mcp" or name.startswith("qidi-mcp-"):
                check_worker(env, worker, name, images["connector"])


def existing_project(env):
    project = "slice-studio-" + env["STUDIO_PRINTER_ID"]
    names = docker(
        env,
        "container",
        "ls",
        "-a",
        "--filter",
        "label=com.docker.compose.project=" + project,
        "--format",
        "{{.Names}}",
    )
    for name in names.splitlines():
        record = json.loads(
            docker(env, "container", "inspect", "--format", "{{json .}}", "--", name)
        )
        labels = record["Config"]["Labels"]
        require(record["Image"] == env["STUDIO_DASHBOARD_IMAGE"])
        require(labels["com.docker.compose.project.working_dir"] == str(ROOT))
        values = dict(item.split("=", 1) for item in record["Config"]["Env"])
        check_binding(env, values)


def environment():
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(Path.home()),
        "STUDIO_ROOT": str(ROOT),
        "STUDIO_UID": str(os.getuid()),
        "STUDIO_GID": str(os.getgid()),
        "STUDIO_MANAGER": str(ROOT) + ".manager",
        "STUDIO_PRIVATE": str(ROOT) + ".state",
        "STUDIO_MANAGED_CALIBRATION": "1",
    }


class Preflight:
    def __init__(self):
        self.problems = []
        self.env = environment()

    def test(self, remedy, operation, *args, **kwargs):
        try:
            operation(*args, **kwargs)
            return True
        except ERRORS:
            self.problems.append(remedy)
            return False

    def configure(self, path):
        env = self.env
        self.test(
            "Use a private operator-owned Core profile with supported fields only.",
            lambda: env.update(profile(path)),
        )
        self.problems.extend(
            f"Set {key} in the Core profile." for key in REQUIRED if not env.get(key)
        )
        if not os.getuid() or not os.getgid():
            self.problems.append("Use the non-root operator who owns this installation.")
        if env.get("STUDIO_VISION", "0") not in ("0", "1"):
            self.problems.append("Choose 0 or 1 for STUDIO_VISION.")
        self.test("Set a valid operator network range.", lambda: ip_network(env["STUDIO_NETWORK"]))
        self.test("Use matching printer and camera hosts without credentials.", origins, env)
        selected = self.test("Check the approved inventory and destination ID.", select, env)
        self.test(
            "Install matching TLS files with a valid name, date and private key.", credentials, env
        )
        if selected:
            device = env["STUDIO_PRINTER_ID"]
            root = WORKERS / device
            env.update(
                STUDIO_EXECUTION=str(root),
                STUDIO_WORK=str(root / "work"),
                STUDIO_STAGING=str(root / "staging"),
            )
            self.test(
                "Confirm job ownership before attaching this printer.", check_identity, ROOT, device
            )
            self.test("Prepare the private status directory for this printer.", self.status_folder)
            self.test(
                "Check the dedicated work, staging, calibration and reference directories.",
                workspace,
                env,
            )

    def status_folder(self):
        folder = Path(self.env["STUDIO_FLEET_STATUS_ROOT"]) / self.env["STUDIO_PRINTER_ID"]
        directory(folder)
        info = folder.stat()
        require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700)

    def storage(self):
        private = Path(self.env["STUDIO_PRIVATE"])
        manager = Path(self.env["STUDIO_MANAGER"])
        for name in DATA:
            self.test(
                f"Prepare the {name} data directory.",
                directory,
                ROOT / name,
                writable=name not in ("profiles", "bases"),
            )
        self.test("Initialize private vision storage.", directory, private / "vision")
        self.test("Prepare template storage.", directory, private / "template", writable=False)
        self.test(
            "Check the private state version.",
            lambda: require(regular(private / "schema").read_text() == "1"),
        )
        self.test("Prepare the broker exchange.", directory, manager / "ipc")
        for name, remedy in (
            ("dashboard/lan/login.hash", "Create the operator password hash."),
            ("profiles/machine.json", "Install the reviewed machine profile."),
        ):
            self.test(remedy, self.readable, ROOT / name)

    @staticmethod
    def readable(path):
        require(regular(path).is_file() and path.stat().st_size and os.access(path, os.R_OK))

    def components(self):
        env = self.env
        engine = self.test(
            "Check the dedicated engine identity, access and resource delegation.",
            verify_engine,
            env,
        )
        images = {}
        trusted = Path(env["STUDIO_MANAGER"]) / "trusted"
        approved = self.test(
            "Approve a signed component catalog for this release.",
            lambda: images.update(component_catalog.verified(regular(trusted))),
        )
        if approved:
            env["STUDIO_DASHBOARD_IMAGE"] = images["dashboard"]
            for role in component_catalog.ROLES:
                if role == "dashboard" or engine:
                    self.test(
                        f"Load the approved {role} image.",
                        available,
                        env,
                        images[role],
                        role != "dashboard",
                    )
            if "STUDIO_HOST" in env:
                self.test(
                    "Reconcile an existing Core project before changing its release or binding.",
                    existing_project,
                    env,
                )
            if engine and "STUDIO_HOST" in env:
                self.test(
                    "Reconcile conflicting connectors while idle before starting Core.",
                    connectors,
                    env,
                    images,
                )

    def validate(self):
        self.components()
        self.test(
            "Use compatible Docker Compose and the matching Core deployment files.",
            compose,
            self.env,
            "config",
            "--quiet",
        )

    def launch(self, path, check):
        self.configure(path)
        self.storage()
        if check or self.problems:
            self.validate()
        else:
            self.test(
                "Inspect the private deployment logs and check for concurrent launches.", self.start
            )
        for message in self.problems:
            print("Administrator:", message)
        if self.problems:
            return 1
        print(
            "Core prerequisites passed." if check else "Core launched. Sign in to verify readiness."
        )
        return 0

    def start(self):
        # Serialize competing launches sharing an inventory, without writing to the inventory.
        with locked_inventory(self.env):
            self.validate()
            if not self.problems:
                compose(
                    self.env,
                    "up",
                    "-d",
                    "--no-build",
                    "--no-recreate",
                    "--pull",
                    "never",
                    "broker",
                    "lan",
                )


@contextmanager
def locked_inventory(env):
    import fcntl

    with Path(env["STUDIO_FLEET_FILE"]).open("rb") as inventory_file:
        fcntl.flock(inventory_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument(
        "--check", action="store_true", help="Inspect prerequisites without launching."
    )
    args = parser.parse_args()
    if not hasattr(os, "getuid"):
        print("Administrator: Use the supported Linux host for managed Core.")
        return 1
    return Preflight().launch(args.profile, args.check)


if __name__ == "__main__":
    raise SystemExit(main())
