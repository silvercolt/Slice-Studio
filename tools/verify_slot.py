"""Check the signed local catalog against the verified release and worker engine."""

import os
from pathlib import Path

import component_catalog
from deploy.resolve_worker import resolve
from deploy.provenance import inspect, run


def verify(env):
    approved = component_catalog.verified(Path(env["STUDIO_MANAGER"]) / "trusted")
    publisher = approved["publisher"]
    if publisher.get("manifest") != env["STUDIO_PROOF"]:
        raise ValueError("Missing official inventory")
    for key, identity in (("dashboard", inspect), ("connector", resolve)):
        if (
            key not in publisher["roles"]
            or identity(env["STUDIO_" + key.upper() + "_IMAGE"]) != approved[key]
        ):
            raise ValueError("Release mismatch")
    for role in ("connector", "slicer", "vision"):
        expected = approved[role]
        if expected == "disabled":
            continue
        actual = run(
            "docker",
            "--host",
            "unix://" + env["STUDIO_ENGINE_SOCKET"],
            "image",
            "inspect",
            "--format",
            "{{.Id}}",
            expected,
        )
        if actual != expected:
            raise ValueError("Missing approved worker")


if __name__ == "__main__":
    verify(os.environ)
