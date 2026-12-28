import fcntl
import hashlib
import json
import logging
import os
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import v6monitor as v

import studio_config as config

from . import notify as n

DIR = Path(__file__).resolve().parent
import control69
import learning70

THRESHOLD = 0.55
NEEDED = 2
FILE = DIR / "vision.json"
from .graph86 import context86, evaluate86
from .infer66 import worker


def predict(frame):
    return worker.predict(frame)


def active(q):
    p = q["print_stats"]
    return (
        p["state"] == "printing"
        and bool(p["filename"])
        and q["webhooks"]["state"] == "ready"
        and q["pause_resume"]["is_paused"] is False
        and q["virtual_sdcard"]["is_active"] is True
    )


def identify(q):
    if not active(q):
        return None
    jobs = v.get("/server/history/list?limit=1&order=desc")["jobs"]
    if not jobs:
        return None
    j = jobs[0]
    if (
        j.get("status") != "in_progress"
        or j.get("end_time") is not None
        or not j.get("job_id")
        or not j.get("start_time")
        or j.get("filename") != q["print_stats"]["filename"]
    ):
        return None
    return hashlib.sha256(
        json.dumps([j["job_id"], j["start_time"], j["filename"]]).encode()
    ).hexdigest()


def confirm(identity, position, started):
    info = v.get("/server/info")
    if (
        info.get("klippy_connected") is not True
        or info.get("klippy_state") != "ready"
        or info.get("failed_components")
    ):
        return False
    q = v.current()["status"]
    if identify(q) != identity:
        return False
    q = v.current()["status"]
    return (
        active(q)
        and q["print_stats"]["filename"] == started
        and q["virtual_sdcard"]["file_position"] >= position
    )


def overlap(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return w * h / max(0.000001, min((x[2] - x[0]) * (x[3] - x[1]) for x in [a, b])) >= 0.15


def motion(prev, r, job, now, layer, minimum=4):
    import base64

    if not job or not layer or not 1 <= layer <= 5 or not r.get("surface"):
        return {}
    data = base64.b64decode(r["surface"], validate=True)
    if len(data) != 600:
        return {}
    codes = [((b >> (7 - i)) & 1) + 2 * ((b >> (6 - i)) & 1) for b in data for i in (0, 2, 4, 6)]
    last = prev if prev.get("job") == job and 2 <= now - prev.get("at", 0) <= 18 else {}
    flat = {i for i, c in enumerate(codes) if c == 1}
    anchors = set(last.get("anchors", [])) | (
        flat & set(last.get("flat", [])) & set(last.get("older", []))
    )
    change = {i for i in anchors if codes[i] in (2, 3)}
    result = dict(
        anchors=sorted(anchors), flat=sorted(flat), older=last.get("flat", []), changes=len(change)
    )
    for i in sorted(change):
        region = [k for k in change if abs(i // 80 - k // 80) <= 2 and abs(i % 80 - k % 80) <= 2]
        if len(region) >= minimum and len(flat) > 10:
            x = i % 80
            y = i // 80
            result["area"] = [
                max(0, x - 3) / 80,
                (30 + y - 3) / 60,
                min(80, x + 4) / 80,
                min(60, 30 + y + 4) / 60,
            ]
            break
    return result


def assess(prev, r, job, digest, now, threshold=THRESHOLD):
    b = r["box"]
    hit = (
        r["score"] >= threshold and len(b) == 4 and 0 <= b[0] < b[2] <= 1 and 0 <= b[1] < b[3] <= 1
    )
    same = prev.get("job") == job and 2 <= now - prev.get("at", 0) <= 18
    if prev.get("job") == job and digest in prev.get("frames", []):
        raise ValueError("Repeated frame")
    streak = 1 if hit else 0
    if (
        same
        and hit
        and prev.get("kind", "strand") == "strand"
        and prev.get("streak", 0)
        and overlap(b, prev["box"])
    ):
        streak = min(NEEDED, prev["streak"] + 1)
    return dict(
        at=now,
        score=round(r["score"], 4),
        box=b,
        job=job,
        frames=((prev.get("frames", []) if same else []) + [digest])[-4:],
        streak=streak,
        status="Repeated detection"
        if streak == NEEDED
        else "Checking possible defect"
        if hit
        else "Monitoring",
    )


def enrich71(s, prev, r, job, now, layer):
    # Keep independent consecutive evidence for each additional view.
    tr = r.get("track") or {}
    cr = r.get("crop") or {}
    s.update(track=tr, crop=cr, extra={})
    if not job or not layer or tr.get("state") == "duplicate":
        return
    prior = (
        prev.get("extra", {})
        if prev.get("job") == job and 2 <= now - prev.get("at", 0) <= 18
        else {}
    )
    for kind, o in [("shift", tr), ("detail", cr)]:
        box = o.get("box") or []
        if len(box) != 4 or not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
            continue
        if kind == "shift":
            if layer > 5 or tr.get("state") != "shift" or tr.get("matches", 0) < 3:
                continue
            if tr["dx"] ** 2 + tr["dy"] ** 2 < 16:
                continue
        elif not (0.68 <= o.get("score", 0) <= 1 and (box[1] + box[3]) / 2 > 0.48):
            continue
        s["extra"][kind] = o
        old = prior.get(kind, {})
        match = bool(old and overlap(box, old["box"]))
        if match and kind == "shift":
            match = abs(old["dx"] - tr["dx"]) <= 2 and abs(old["dy"] - tr["dy"]) <= 2
        if s["streak"] >= NEEDED:
            continue
        if match or not s["streak"]:
            s.update(
                kind=kind,
                box=box,
                streak=2 if match else 1,
                status="Possible part movement"
                if kind == "shift"
                else "Possible loose strands in close-up",
            )


def pause():
    req = urllib.request.Request(v.PRINTER + "/printer/print/pause", method="POST", data=b"")
    with urllib.request.build_opener(urllib.request.ProxyHandler({}), v.Direct()).open(
        req, timeout=15
    ) as res:
        return json.load(res).get("result") == "ok"


def decide(s, job, position, filename, started):
    if s["streak"] < NEEDED:
        return
    if (DIR / "manual-only").exists() or not job:
        s["status"] = "Possible print defect · manual inspection required"
        n.queue(
            "vision:" + str(job or filename),
            "Possible print defect",
            "Repeated camera detections. Check the printer. No pause was issued.",
        )
        return
    marker = DIR / ("pause-" + job)
    if marker.exists():
        s["status"] = "Already handled · verify this print manually"
        return
    if (
        not confirm(job, position, filename)
        or time.monotonic() - started > 22
        or (DIR / "manual-only").exists()
    ):
        s.update(status="Job changed or stale · pause blocked", streak=0)
        n.queue(
            "blocked:" + job,
            "Check printer",
            "Repeated camera detections. Job could not be reconfirmed. No pause sent.",
        )
        return
    try:
        with marker.open("x") as f:
            f.write(str(s["at"]))
            f.flush()
            os.fsync(f.fileno())
    except FileExistsError:
        return
    # One request per printer job, including across worker restarts. Never retry an uncertain response.
    ok = False
    try:
        if pause():
            for _ in range(4):
                time.sleep(1)
                q = v.current()["status"]
                if (
                    q["print_stats"]["filename"] == filename
                    and q["pause_resume"]["is_paused"] is True
                    and q["print_stats"]["state"] == "paused"
                ):
                    ok = True
                    break
    except Exception:
        logging.warning("Unable to verify automatic pause")
    s["status"] = "Automatic pause confirmed" if ok else "Pause unconfirmed · inspect printer now"
    s["action"] = dict(at=s["at"], text=s["status"])
    n.queue(
        "paused:" + job,
        s["status"],
        (
            "Possible part displacement"
            if s.get("kind") == "shift"
            else "Possible lifting or surface damage"
            if s.get("kind") == "lift"
            else "Possible loose filament"
        )
        + " detected twice. Inspect the printer in person before any further action.",
    )


def combine83(s, prev, r, job, now, layer):
    # Use the same job, fresh frames and existing overlap rule as the primary detector.
    t = r.get("texture") or {}
    tr = s.get("track") or {}
    limited = t.get("limited", True) or tr.get("state") in ("unavailable", "duplicate", "obscured")
    s.update(texture=t, limited=limited)
    if not job or not layer or not t or tr.get("state") == "duplicate":
        return
    same = (
        prev.get("job") == job
        and 2 <= now - prev.get("at", 0) <= 18
        and 0 <= layer - (prev.get("layer") or 0) <= 4
    )
    last = prev.get("texture", {}) if same else {}
    near = bool(last.get("box") and overlap(last["box"], t["box"]))
    # A moving bed can shift vertically across the image as the model grows.
    # Later motion is advisory unless accompanied by independent strand evidence.
    shift = tr.get("state") == "shift" and tr.get("matches", 0) >= 4 and abs(tr.get("dx", 0)) >= 4
    t["moved"] = bool(shift)
    t["run"] = (
        min(12, last.get("run", 0) + 1) if shift and same and last.get("moved") else int(shift)
    )
    base = last.get("base", []) if same else []
    t["base"] = (base + [t["area"]])[-15:]
    growing = len(base) >= 3 and t["area"] >= min(base) + 7 and t["dense"] >= 10
    strong = t["dense"] >= 13 and t["area"] >= 17
    enhanced = t.get("enhanced", 0) >= 0.65 and t["dense"] >= 8
    severe = t["dense"] >= 22 and t["area"] >= 32
    t.update(growing=growing, strong=strong, severe=severe, enhancedHit=enhanced)
    # Never let auxiliary evidence mask an existing confirmed detection.
    if s["streak"] >= NEEDED:
        return
    if strong or enhanced:
        prior = near and (last.get("strong") or last.get("enhancedHit"))
        corroborated = (
            (growing and last.get("growing"))
            or (severe and last.get("severe"))
            or (enhanced and last.get("enhancedHit"))
            or (shift and t["run"] >= 2)
        )
        if prior and corroborated:
            s.update(kind="strand", box=t["box"], streak=2, status="Repeated strand texture")
        elif not s["streak"]:
            s.update(
                kind="strand", box=t["box"], streak=1, status="Checking possible tangled filament"
            )
    if s["streak"]:
        return
    if t["run"] >= 2 or growing or t["dense"] >= 8 and t["area"] >= 13:
        s.update(status="Possible displacement" if t["run"] >= 2 else "Possible strand buildup")
    elif limited:
        s.update(status="Limited visibility")


_lock83 = threading.Lock()
_cache83 = {}
_reviewer83 = None
_runner83 = """import sys,subprocess,json,signal
for_request=sys.stdin
while True:
    signal.alarm(180)
    line=for_request.readline()
    if not line:break
    signal.alarm(45)
    cmd=['/engine/llama-cli','-m','/engine/qwen.gguf','-t','2','-c','512','-n','24','--temp','0','--no-display-prompt','-cnv','-st','-p',json.loads(line)]
    output=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,timeout=32,check=True).stdout.decode().strip()
    print(json.dumps(output.lower()[:400]),flush=True)
"""


def query83(prompt):
    if not Path("/var/opt/slice-studio/engine/llama-cli").is_file():
        raise RuntimeError("Optional language model unavailable")
    global _reviewer83
    import select

    if _reviewer83 is None or _reviewer83.poll() is not None:
        _reviewer83 = subprocess.Popen(
            CMD83 + ["-Bu", "-c", _runner83],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    p = _reviewer83
    try:
        p.stdin.write((json.dumps(prompt) + "\n").encode())
        p.stdin.flush()
        if not select.select([p.stdout], [], [], 125)[0]:
            raise TimeoutError()
        return json.loads(p.stdout.readline(4096))
    except Exception:
        p.stdin.close()
        if p.poll() is None:
            p.terminate()
        p.wait(timeout=5)
        raise


def reason83(t, shift, limited, score, history=""):
    evidence = []
    if t.get("growing"):
        evidence.append("There is a growing cluster of loose strands.")
    elif t.get("dense", 0) >= 8:
        evidence.append("Possible crossing filament strands appear in a dark area.")
    if score >= 0.65:
        evidence.append("A brighter view shows filament tangles.")
    if shift:
        evidence.append("The print has repeatedly moved sideways across the bed.")
    if limited:
        evidence.append(
            "Visibility is limited." if evidence else "The camera view is obscured or dark."
        )
    if t.get("liftReview"):
        evidence.append("A surface change may indicate lifting or toolhead obstruction.")
    if not evidence and t.get("detectorCue"):
        evidence.append("The camera classifier flagged possible loose strands.")
    if not evidence:
        return "Insufficient evidence for a second opinion"
    prompt = (
        "You are inspecting an FDM 3D printer. "
        + history
        + "Current scan: "
        + " ".join(evidence)
        + " Summarize the most likely problem in under 10 words."
    )
    answer = query83(prompt)

    def mentions(*terms):
        return any(word in answer for word in terms)

    if (t.get("dense", 0) >= 8 or score >= 0.65 or t.get("detectorCue")) and mentions(
        "tangl", "strand", "string", "spaghetti", "filament"
    ):
        return "Inspect for tangled strands near the nozzle"
    if shift and mentions("shift", "slip", "move", "bed", "detach", "adhesion", "displac"):
        return "Check whether the part has shifted on the bed"
    if limited and mentions("dark", "light", "obscur", "camera", "visib", "block", "view"):
        return "Inspect the obscured area in person"
    if t.get("liftReview") and mentions("lift", "bed", "surface", "adhesion", "occlu", "obstruct"):
        return "Inspect the edge of the part when the head clears"
    return "Inconclusive · inspect manually"


def advise83(s, prev, job, now):
    if not job:
        return
    t = s.get("texture") or {}
    shift = t.get("run", 0) >= 2
    weak = bool(s.get("limited"))
    s["poorViews"] = (
        min(20, 1 + (prev.get("poorViews", 0) if prev.get("job") == job else 0)) if weak else 0
    )
    if s["poorViews"] == 5:
        n.queue(
            "obscured:" + job,
            "Limited camera visibility",
            "Several scans were obscured. Inspect the print in person.",
        )
    if (
        (shift or s["status"] == "Possible strand buildup")
        and s["status"] == prev.get("status")
        and prev.get("job") == job
    ):
        n.queue(
            "watch83:" + job,
            s["status"],
            "Repeated unusual camera readings. Inspect the print and bed attachment.",
        )
    category = (
        "texture"
        if t.get("dense", 0) >= 8 or s.get("kind") == "strand" and s["streak"]
        else "shift"
        if shift
        else "visibility"
        if s["poorViews"] >= 3
        else ""
    )
    h = s.get("graph", {})
    if s["kind"] == "lift" and s["streak"] or s["status"] == "Possible lift pattern":
        category = "lift"
        t = dict(t, liftReview=True)
    if not category:
        return
    history = context86(h)
    if not history:
        counts = s.get("adaptive", {}).get("reviewed", {})
        facts = [
            str(counts[k]) + " " + word
            for k, word in [("good", "normal"), ("lift", "lifting"), ("strand", "loose strands")]
            if counts.get(k)
        ]
        if facts:
            history = (
                "Similar earlier runs by filename and phase, weaker evidence only: "
                + ", ".join(facts)
                + ". Prioritize current observations. "
            )
    if category == "texture" and s["streak"]:
        t = dict(t, detectorCue=True)
    key = (job, category, shift, weak, bool(t.get("growing")), history)
    at, msg = _cache83.get(key, (0, ""))
    if 0 <= now - at < 60:
        h["advisory"] = (
            "Used graph context"
            if history and not msg.startswith("Model unavailable")
            else "Standard review"
        )
        s["advice"] = msg
        return
    if not _lock83.acquire(False):
        return

    def run():
        try:
            result = reason83(t, shift, weak, t.get("enhanced", 0), history)
        except Exception:
            logging.warning("Local advisory review unavailable")
            result = "Model unavailable · inspect manually"
        if time.time() - now < 45:
            _cache83[key] = (now, result)
        _lock83.release()

    if len(_cache83) > 16:
        _cache83.clear()
    h["advisory"] = "Reviewing graph and scan" if history else "Reviewing scan only"
    s["advice"] = "Reviewing scan measurements…"
    threading.Thread(target=run, daemon=True).start()


CMD83 = [
    "docker",
    "run",
    "-i",
    "--rm",
    "--network=none",
    "--read-only",
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
    "--user=65534:65534",
    "--cpus=1.5",
    "--memory=1100m",
    "--pids-limit=32",
    "--pull=never",
    "-v",
    "/var/opt/slice-studio/engine:/engine:ro",
    "-e",
    "LD_LIBRARY_PATH=/engine",
    "--entrypoint=python",
    config.DETECTOR,
]


def scan():
    prev = n.read(FILE, {})
    now = int(time.time())
    state = v.snapshot()

    def finish(s):
        for k in ("action", "incident"):
            if k in prev and k not in s:
                s[k] = prev[k]
        if "score" in s or "misses" in s:
            try:
                log = DIR / "checks69.jsonl"
                try:
                    from .archive91 import retain

                    retain(DIR, s, frame)
                except Exception:
                    logging.debug("No run image available", exc_info=True)
                if log.exists() and log.stat().st_size > 2000000:
                    log.replace(DIR / "checks69.previous")
                with log.open("a") as out:
                    out.write(
                        json.dumps(
                            {
                                k: s.get(k)
                                for k in (
                                    "at",
                                    "job",
                                    "layer",
                                    "score",
                                    "kind",
                                    "changes",
                                    "streak",
                                    "status",
                                    "track",
                                    "crop",
                                    "texture",
                                    "limited",
                                    "advice",
                                    "graph",
                                )
                            }
                        )
                        + "\n"
                    )
            except OSError:
                logging.warning("Scan log unavailable")
        n.write(FILE, s)

    if (
        not state.get("online")
        or now - state.get("checked", 0) > 40
        or state.get("mode") != "printing"
    ):
        worker.close()
        finish(
            dict(
                at=now,
                status="Waiting for active print" if state.get("online") else "Printer offline",
                streak=0,
            )
        )
        return
    try:
        started = time.monotonic()
        q = v.current()["status"]
        if not active(q):
            finish(dict(at=now, status="Waiting for confirmed printing state", streak=0))
            return
        stats = q["print_stats"]
        segment = v.phase(state, q)
        if segment == "startup" or (
            segment == "unknown" and (stats.get("print_duration") or 0) < 60
        ):
            # Load the model during preparation but never assess a startup frame.
            try:
                worker.warm()
            except Exception:
                logging.warning("Detector warmup pending")
            finish(dict(at=now, status="Waiting for first layer", streak=0))
            return
        if not worker.warm():
            raise RuntimeError("Detector is warming up")
        job = identify(q)
        filename = q["print_stats"]["filename"]
        frame = v.jpeg(v.fetch(v.CAMERA + "&vision=" + str(time.time_ns()), 4194304))
        if not frame.startswith(b"\xff\xd8") or not frame.endswith(b"\xff\xd9"):
            raise ValueError("Invalid image")
        worker.track_id = job or ""
        r = predict(frame)
        if time.monotonic() - started > 22:
            raise ValueError("Stale detector response")
        layer = (stats.get("info") or {}).get("current_layer")
        shift = motion(prev, r, job, now, layer)
        try:
            adaptive = learning70.profile(filename, job, layer, r["score"], shift.get("changes", 0))
        except Exception:
            logging.exception("Learning unavailable, using base checks")
            adaptive = {"offline": True}
        labels = adaptive.pop("_labels", {})
        s = assess(
            prev,
            r,
            job or "unverified:" + filename,
            hashlib.sha256(frame).hexdigest(),
            now,
            adaptive.get("threshold", THRESHOLD),
        )
        s.update(kind="strand", layer=layer, adaptive=adaptive)
        if adaptive.get("minimum") == 3 and not shift.get("area"):
            shift = motion(prev, r, job, now, layer, 3)
        s.update(shift)
        if s.get("area") and s["streak"] < NEEDED:
            hit = (
                prev.get("kind") == "lift"
                and prev.get("job") == job
                and 2 <= now - prev.get("at", 0) <= 18
                and overlap(s["area"], prev["box"])
            )
            s.update(
                kind="lift",
                box=s["area"],
                streak=2 if hit else 1,
                status="Possible lift or surface breakup",
            )
        enrich71(s, prev, r, job, now, layer)
        combine83(s, prev, r, job, now, layer)
        if not adaptive.get("offline"):
            evaluate86(s, prev, r, job, now, layer, filename, labels, overlap)
        else:
            s["graph"] = dict(state="Labels unavailable · standard scans active")
        try:
            advise83(s, prev, job, now)
        except Exception:
            logging.exception("Supplemental review unavailable")
        if s["streak"] == NEEDED:
            if not job or not (DIR / ("pause-" + job)).exists():
                s["incident"] = dict(
                    at=now,
                    score=s["score"],
                    box=s["box"],
                    kind=s["kind"],
                    crop=s["crop"].get("score"),
                )
                tmp = DIR / "incident.tmp"
                tmp.write_bytes(frame)
                tmp.replace(DIR / "incident.jpg")
            with control69.exclusive():
                decide(s, job, q["virtual_sdcard"]["file_position"], filename, started)
        elif not job:
            s["status"] = "Job ID unverified · alerts only"
        if job:
            try:
                if (
                    adaptive.get("unusual")
                    and not s["streak"]
                    and not s["status"].startswith("Possible")
                ):
                    s["status"] = "Unusual for this model · inspect print"
                    if (
                        prev.get("adaptive", {}).get("unusual")
                        and prev.get("job") == job
                        and 2 <= now - prev.get("at", 0) <= 18
                    ):
                        n.queue(
                            "pattern:" + job,
                            "Unusual camera readings",
                            "Two scans differed from this model’s earlier prints. Inspect the plate. No pause from history alone.",
                        )
                learning70.remember(s, prev, filename, frame)
            except Exception:
                logging.exception("Failed to save learning data")
                s["adaptive"] = {"offline": True}
            try:
                from . import feedback

                feedback.record(s, filename, frame)
            except Exception:
                logging.exception("Review frame unavailable")
        finish(s)
    except Exception:
        misses = prev.get("misses", 0) + 1
        finish(
            dict(
                at=int(time.time()),
                status="Camera or detector unavailable · inspect manually",
                streak=0,
                misses=misses,
            )
        )
        if misses == 3:
            n.queue(
                "unavailable:" + str(now // 1800),
                "Camera monitoring unavailable",
                "Three checks failed. Inspect the active print in person.",
            )


def loop():
    while True:
        try:
            with (DIR / "camera.lock").open("a") as f:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if time.time() - n.read(FILE, {}).get("at", 0) >= 3:
                    scan()
        except BlockingIOError:
            logging.debug("Another worker has the scan lock")
        except Exception:
            logging.exception("Vision worker error")
        time.sleep(3)


def routes(app):
    from flask import abort, jsonify, send_file

    n.routes(app)
    try:
        learning70.init()
    except Exception:
        logging.exception("Learning unavailable")
    learning70.routes(app)
    from . import feedback

    def live_job():
        q = v.current()["status"]
        return control69.identity(q), q["print_stats"]["state"] == "paused"

    feedback.install(app, live_job)

    @app.get("/api/vision")
    def vision():
        s = n.read(FILE, {})
        return jsonify(
            **{
                k: s[k]
                for k in [
                    "at",
                    "score",
                    "status",
                    "streak",
                    "action",
                    "incident",
                    "track",
                    "crop",
                    "kind",
                    "changes",
                    "layer",
                    "adaptive",
                    "texture",
                    "limited",
                    "advice",
                    "graph",
                ]
                if k in s
            },
            stale=time.time() - s.get("at", 0) > 45,
            enabled=os.getenv("STUDIO_VISION") == "1" and not (DIR / "manual-only").exists(),
            threshold=THRESHOLD,
            needed=NEEDED,
        )

    @app.get("/api/incident")
    def incident():
        if not (DIR / "incident.jpg").is_file():
            abort(404)
        return send_file(DIR / "incident.jpg", mimetype="image/jpeg")


def start():
    for fn in (loop, n.dispatch):
        threading.Thread(target=fn, name="plus4-" + fn.__name__, daemon=True).start()
