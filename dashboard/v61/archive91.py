"""Keep the last frame and compact detector events for up to 60 monitored runs."""

import json
import re


def retain(root, s, frame):
    key = s.get("job", "")
    if not re.fullmatch("[0-9a-f]{64}", key) or not frame:
        return
    path = root / "runs91"
    path.mkdir(exist_ok=True)
    log = path / (key + ".jsonl")
    if not log.exists():
        for old in sorted(path.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[59:]:
            old.with_suffix(".jpg").unlink(missing_ok=True)
            old.unlink(missing_ok=True)
    if not log.exists() or log.stat().st_size < 8000000:
        with log.open("a") as out:
            out.write(
                json.dumps(
                    {
                        k: s.get(k)
                        for k in ("job", "at", "layer", "status", "score", "streak", "kind")
                    }
                )
                + "\n"
            )
    tmp = path / (key + ".tmp")
    tmp.write_bytes(frame)
    tmp.replace(log.with_suffix(".jpg"))
