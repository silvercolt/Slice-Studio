import base64
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import studio_config as config

D = config.vision_state(Path(__file__).resolve().parent)
PUB = D / "public.txt"
KEY = D / "vapid.pem"


def code(x):
    return base64.urlsafe_b64encode(x).rstrip(b"=").decode()


def init():
    from cryptography.hazmat.primitives import serialization as s
    from cryptography.hazmat.primitives.asymmetric import ec

    if not KEY.exists():
        k = ec.generate_private_key(ec.SECP256R1())
        with KEY.open("xb") as f:
            f.write(k.private_bytes(s.Encoding.PEM, s.PrivateFormat.PKCS8, s.NoEncryption()))
    k = s.load_pem_private_key(KEY.read_bytes(), password=None)
    PUB.write_text(
        code(k.public_key().public_bytes(s.Encoding.X962, s.PublicFormat.UncompressedPoint))
    )


def validate(sub):
    endpoint = sub["endpoint"]
    url = urlsplit(endpoint)
    allowed = (
        url.hostname
        in (
            "fcm.googleapis.com",
            "updates.push.services.mozilla.com",
            "web.push.apple.com",
            "push.services.mozilla.com",
        )
        or (url.hostname or "").endswith(".notify.windows.com")
        or (url.hostname or "").endswith(".push.apple.com")
    )
    if (
        len(endpoint) > 4096
        or not allowed
        or url.scheme != "https"
        or url.port not in (None, 443)
        or url.username is not None
        or url.fragment
        or not url.path.startswith("/")
        or not re.fullmatch("[a-z0-9.-]+(?::443)?", url.netloc)
    ):
        raise ValueError()
    keys = {k: sub["keys"][k] for k in ("p256dh", "auth")}
    for k, size in [("p256dh", 65), ("auth", 16)]:
        if (
            not re.fullmatch("[a-zA-Z0-9_-]{20,100}", keys[k])
            or len(base64.urlsafe_b64decode(keys[k] + "==")) != size
        ):
            raise ValueError()
    return {"endpoint": endpoint, "keys": keys}


def sid(sub):
    return hashlib.sha256(sub["endpoint"].encode()).hexdigest()


def deliver(sub, title, body, event=None):
    import requests
    from pywebpush import webpush

    class Safe(requests.Session):
        def request(self, *args, **kw):
            kw["allow_redirects"] = False
            return super().request(*args, **kw)

    with Safe() as sess:
        r = webpush(
            subscription_info=validate(sub),
            data=json.dumps(dict(title=title, body=body, event=event)),
            vapid_private_key=str(KEY),
            vapid_claims={"sub": "mailto:" + config.EMAIL},
            timeout=10,
            ttl=1800,
            requests_session=sess,
        )
        return r.status_code in (200, 201, 202)


if __name__ == "__main__":
    os.umask(0o077)
    sys.path.insert(0, str(Path(__file__).with_name("pushdeps")))
    if "--init" in sys.argv:
        init()
    else:
        try:
            sub, title, body, event = json.load(sys.stdin)
            ok = deliver(sub, title, body, event)
            sys.exit(0 if ok else 1)
        except Exception as e:
            r = getattr(e, "response", None)
            sys.exit(2 if r is not None and r.status_code in (404, 410) else 1)
