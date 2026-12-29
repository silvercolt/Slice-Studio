"""Bounded graph retrieval for vision, independent of printer commands."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

JOBS = Path(__file__).resolve().parents[2] / "jobs"
INDEX = Path(__file__).resolve().parent.parent / "monitor/evidence86.json"
_cache = (None, None)


@lru_cache(maxsize=64)
def fresh86(jid, sha):
    # Slices can start before the next scheduled graph publication.
    import re

    if not re.fullmatch("[a-f0-9]{32}", jid) or not sha:
        return None
    p = JOBS / jid
    report = json.loads((p / "report.json").read_bytes())
    if report["job"] != jid or report["sha256"] != sha:
        return None
    s = report["spool"]
    material = {k: s.get(k) for k in ("brand", "product", "rgb", "diameter_mm")}
    return dict(
        mesh=report["input_sha256"],
        layer=json.loads((p / "presets/process.json").read_bytes()).get("layer_height"),
        material="urn:slicestudio:material:"
        + hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest(),
    )


def read86(now):
    global _cache
    st = INDEX.stat()
    key = (st.st_ino, st.st_mtime_ns, st.st_size)
    if not 0 < st.st_size < 4194304:
        raise ValueError("Index size")
    if key != _cache[0]:
        x = json.loads(INDEX.read_bytes())
        if x.get("schema") != 1 or len(x["records"]) > 120:
            raise ValueError("Index format")
        _cache = (key, x)
    x = _cache[1]
    if not 0 <= now - x["at"] <= 3600:
        raise ValueError("Stale evidence")
    return x


def match86(x, name, job, layer, now, s, r, labels):
    phase = "first" if layer == 1 else "base" if layer <= 5 else "later"
    current = x["files"].get(hashlib.sha256(name.removeprefix(".cache/").encode()).hexdigest())
    if not current:
        import tracking67

        reg = tracking67.info(name)
        if reg:
            current = fresh86(reg["job"], reg.get("sha256"))
    if not current:
        return dict(state="Awaiting indexed slice")
    sig = bytes.fromhex(r.get("signature", ""))
    buckets = {"strand": set(), "lift": set(), "clear": set(), "similar": set()}
    ids = set()
    for e in x["records"]:
        prev = e["job"]
        label = e["label"]
        if (
            not prev
            or prev == job
            or e["end"] >= now
            or e["phase"] != phase
            or labels.get(e["id"]) != label
        ):
            continue
        src = x["files"][e["file"]]
        same = src["mesh"] == current["mesh"]
        stock = src["material"] == current["material"]
        if label in ("strand", "lift") and same:
            buckets[label].add(prev)
            ids.add(e["id"])
        elif label == "strand" and stock:
            buckets["similar"].add(prev)
            ids.add(e["id"])
        elif (
            label == "good"
            and same
            and stock
            and current.get("layer")
            and current["layer"] == src.get("layer")
            and layer == e["layer"]
            and e["alert"]
            and e["tiles"] is not None
            and abs(s.get("changes", 0) - e["tiles"]) <= 1
            and len(sig) == 160
            and e.get("signature")
        ):
            ref = bytes.fromhex(e["signature"])
            if (
                len(ref) == 160
                and sum(abs(a - b) for a, b in zip(sig, ref, strict=False)) <= 45
                and max(abs(a - b) for a, b in zip(sig, ref, strict=False)) <= 4
            ):
                buckets["clear"].add(prev)
                ids.add(e["id"])
    occluded = len(sig) == 160 and any(
        all(sig[i + 16 * y] >= 11 for y in range(4)) for i in range(3, 13)
    )
    return dict(
        state="Current",
        phase=phase,
        head=occluded,
        examples=sorted(ids)[-8:],
        runs=len(set.union(*buckets.values())),
        **{k: len(v) for k, v in buckets.items()},
    )


def apply86(s, prev, r, job, now, layer, h, overlap):
    s["graph"] = h
    if h.get("state") != "Current" or not job:
        return
    t = s.get("texture") or {}
    tr = s.get("track") or {}
    same = (
        prev.get("job") == job
        and 2 <= now - prev.get("at", 0) <= 18
        and 0 <= layer - (prev.get("layer") or 0) <= 4
        and prev.get("graph", {}).get("phase") == h["phase"]
    )
    last = prev.get("graph", {}) if same else {}
    # Unambiguous or independent evidence always retains its original handling.
    if (
        s["kind"] == "lift"
        and s["streak"] == 2
        and h["clear"]
        and not h["lift"]
        and not h["strand"]
        and last.get("clear")
        and not last.get("recheck")
        and same
        and layer == prev.get("layer")
        and h.get("head")
        and last.get("head")
        and 0 < s.get("changes", 0) <= 9
        and s["changes"] <= prev.get("changes", 0) + 1
        and s["score"] < 0.05
        and (s.get("crop") or {}).get("score", 1) < 0.10
        and t
        and t.get("dense", 99) < 8
        and tr.get("state") in ("watching", "obscured", "acquiring")
        and not s.get("extra")
        and prev.get("kind") == "lift"
        and prev.get("streak") == 1
    ):
        h.update(recheck=True, decision="Known clear view · checking one more frame")
        s.update(streak=1, status="Checking possible lift again")
        return
    if s["streak"] >= 2:
        return
    if (
        h["lift"]
        and layer > 5
        and tr.get("state") == "shift"
        and t.get("run", 0) >= 2
        and not s["streak"]
    ):
        h.update(decision="Prior detachment · inspect for movement")
        s.update(status="Possible lift pattern")
    if h["lift"] and layer <= 5 and s.get("changes", 0) >= 3 and not s["streak"]:
        h.update(decision="Prior lift · check bed adhesion")
        s.update(status="Possible lift pattern")
    if (
        not (h["strand"] or h["similar"])
        or not t
        or tr.get("state") in ("unavailable", "duplicate")
    ):
        return
    if t.get("dense", 0) < 8 or t.get("area", 0) < 13 or t.get("enhanced", 0) < 0.10:
        return
    if (
        h["clear"]
        and not h["strand"]
        and not t.get("strong")
        and not t.get("growing")
        and t.get("enhanced", 0) < 0.35
    ):
        h.update(decision="Reviewed normal view · no extra history warning")
        return
    h["strandCue"] = True
    if not s["streak"]:
        h["decision"] = "Prior strands · checking brighter view"
        s.update(status="Possible strand buildup")
    # A different geometry can prompt review only. A matching mesh still needs
    # two distinct overlapping scans, current growth and strong second evidence.
    if (
        h["strand"]
        and last.get("strand")
        and last.get("strandCue")
        and t.get("strong")
        and t.get("growing")
        and t.get("enhanced", 0) >= 0.35
        and s["kind"] == "strand"
        and t["area"] >= prev["texture"]["area"] + 4
        and overlap(t["box"], prev["texture"]["box"])
        and s["frames"][-1] not in prev.get("frames", [])
    ):
        h["decision"] = "Repeated growing strands · brighter view agrees"
        s.update(streak=2, box=t["box"], kind="strand", status="Repeated growing strands")


def evaluate86(s, prev, r, job, now, layer, filename, labels, overlap):
    if not job or not layer:
        return
    try:
        h = match86(read86(now), filename, job, layer, now, s, r, labels)
        trial = dict(s)
        apply86(trial, prev, r, job, now, layer, h, overlap)
        s.update(trial)
    except Exception:
        s["graph"] = dict(state="History unavailable · standard scans active")


def context86(h):
    if not h or h.get("state") != "Current" or not h.get("runs"):
        return ""
    facts = []
    for k, note in [
        ("strand", "matching model with loose strands"),
        ("similar", "other model with same planned filament and loose strands"),
        ("lift", "matching model with lifting"),
        ("clear", "matching clear view previously misflagged"),
    ]:
        if h.get(k):
            facts.append(str(int(h[k])) + " run(s) with " + note)
    return (
        "Earlier reviewed evidence in this phase: "
        + ", ".join(facts)
        + ". Treat history as context only. Prioritize current observations. "
    )
