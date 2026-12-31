"""Offline operator approval and read-only verification of immutable images."""

import advisor_bundle
import base64
import json
import os
import re
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

VERSION = Path(__file__).with_name("VERSION").read_text().strip()
ROLES = ("dashboard", "connector", "slicer", "vision")
MODEL = "0a6ebd8e30dbf6a450c50f9c0a5406f04ba7eb1c99fd5996e888c78bb383b9aa"


def check(doc):
    if doc.get("version") != VERSION or doc.get("model") != MODEL:
        raise ValueError("Incompatible release or model")
    images = doc["images"]
    if set(images) != set(ROLES):
        raise ValueError("Unexpected component set")
    resolved = {role: content_id(role, images[role]) for role in ROLES}
    advisor = doc.get("advisor", "")
    if advisor != "" and (
        not isinstance(advisor, str) or not re.fullmatch("[a-f0-9]{64}", advisor)
    ):
        raise ValueError("Invalid engine fingerprint")
    resolved["advisor"] = advisor
    resolved["publisher"] = doc.get("publisher", {})
    return resolved


def content_id(role, value):
    if role == "vision" and value == "disabled":
        return "disabled"
    if not isinstance(value, str) or not re.fullmatch("sha256:[0-9a-f]{64}", value):
        raise ValueError("Expected local image content ID")
    number = int(value[7:], 16)
    return f"sha256:{number:064x}"


def approve(ids, keys, trusted):
    doc = dict(version=VERSION, model=MODEL, images=dict(zip(ROLES, ids, strict=True)))
    if os.getenv("APPROVE_ADVISOR") == "1":
        doc["advisor"] = advisor_bundle.fingerprint(advisor_bundle.SOURCE)
    proof = os.getenv("STUDIO_PROOF", "")
    if proof:
        if not re.fullmatch("[0-9a-f]{64}", proof):
            raise ValueError("Invalid publisher receipt")
        doc["publisher"] = dict(manifest=proof, roles=os.environ["STUDIO_OFFICIAL"].split(","))
    check(doc)
    path = keys / "signer"
    if not path.exists():
        with path.open("xb") as out:
            out.write(Ed25519PrivateKey.generate().private_bytes_raw())
    key = Ed25519PrivateKey.from_private_bytes(path.read_bytes())
    public = trusted / "authority"
    if not public.exists():
        public.write_bytes(key.public_key().public_bytes_raw())
    if public.read_bytes() != key.public_key().public_bytes_raw():
        raise ValueError("Local authority changed")
    data = json.dumps(doc, sort_keys=True)
    signature = base64.b64encode(key.sign(data.encode())).decode()
    temp = trusted / "catalog.new"
    temp.write_text(json.dumps([data, signature]))
    temp.replace(trusted / "catalog.json")


def verified(trusted):
    public = Ed25519PublicKey.from_public_bytes((trusted / "authority").read_bytes())
    data, signature = json.loads((trusted / "catalog.json").read_bytes())
    public.verify(base64.b64decode(signature, validate=True), data.encode())
    return check(json.loads(data))


if __name__ == "__main__":
    os.umask(0o077)
    approve(sys.argv[1:], Path("/keys"), Path("/trusted"))
    verified(Path("/trusted"))
    print("Approved local component catalog", VERSION)
