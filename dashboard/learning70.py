import studio_config as config

"""Local, bounded online learning. No printer commands."""
import contextlib
import math
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent / "monitor" / "learning70.sqlite"


def family(name):
    base = name.split("/")[-1].casefold()
    return base


def phase(layer):
    return "first" if layer == 1 else "base" if layer and layer <= 5 else "later"


@contextlib.contextmanager
def db():
    c = sqlite3.connect(DB, timeout=0.35)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS stats(job TEXT,model TEXT,phase TEXT,n INTEGER,score REAL,sq REAL,tiles REAL,ts INTEGER,PRIMARY KEY(job,phase));
        CREATE TABLE IF NOT EXISTS samples(id INTEGER PRIMARY KEY AUTOINCREMENT,job TEXT,model TEXT,name TEXT,phase TEXT,layer INTEGER,ts INTEGER,score REAL,tiles INTEGER,reason TEXT,label TEXT,pic BLOB);
        CREATE INDEX IF NOT EXISTS match70 ON samples(model,phase,label);
        """)


def profile(name, job, layer, score, tiles):
    if not job or not layer:
        return {}
    m, p = family(name), phase(layer)
    with db() as c:
        rows = c.execute(
            "SELECT * FROM stats WHERE model=? AND phase=? AND job<>? AND n>=8 ORDER BY ts DESC LIMIT 12",
            (m, p, job),
        ).fetchall()
        labels = dict(c.execute("SELECT id,label FROM samples WHERE label IS NOT NULL").fetchall())
        examples = c.execute(
            "SELECT * FROM samples WHERE model=? AND phase=? AND label IS NOT NULL ORDER BY id DESC LIMIT 180",
            (m, p),
        ).fetchall()
    # Only confirmed examples can increase pause sensitivity. One vote per run.
    votes = {}
    for row in examples:
        if row["job"] == job:
            continue
        if row["score"] is None:
            distance = 0.75 if tiles >= 3 else 2
        else:
            distance = math.hypot(
                (row["score"] - score) / 0.24, (min(15, row["tiles"]) - min(15, tiles)) / 6
            )
        if distance <= 1 and (row["job"] not in votes or distance < votes[row["job"]][0]):
            votes[row["job"]] = (distance, row["label"])
    weight = {k: 0.0 for k in ("lift", "strand", "good")}
    for dist, kind in sorted(votes.values())[:5]:
        weight[kind] += 1 / (0.25 + dist)
    reviewed = {k: sum(label == k for _, label in sorted(votes.values())[:5]) for k in weight}
    threshold = 0.49 if weight["strand"] > weight["good"] else 0.55
    minimum = 3 if weight["lift"] > weight["good"] else 4
    unusual = False
    if rows:
        n = sum(a["n"] for a in rows)
        avg = sum(a["score"] for a in rows) / n
        sd = math.sqrt(max(0, sum(a["sq"] for a in rows) / n - avg * avg))
        unusual = score > max(0.25, avg + max(0.15, 4 * sd)) or tiles > max(
            5, 4 * sum(a["tiles"] for a in rows) / n + 3
        )
    return dict(
        _labels=labels,
        reviewed=reviewed,
        runs=len(rows),
        examples=len(examples),
        threshold=threshold,
        minimum=minimum,
        unusual=unusual,
    )


def remember(s, prev, name, frame):
    layer = s.get("layer")
    if not layer:
        return
    job = s["job"]
    t = s["at"]
    m = family(name)
    p = phase(layer)
    same = prev.get("job") == job
    last = prev.get("saved", 0) if same else 0
    reason = (
        "Confirmed by two scans"
        if s["streak"] == 2
        else "Possible defect"
        if s["streak"]
        else "Unusual for this print"
        if s.get("adaptive", {}).get("unusual")
        else "Sample"
    )
    trigger = (
        reason != "Sample"
        and (not same or reason != prev.get("reason"))
        and (reason.startswith("Confirmed") or t - last >= 15)
    )
    save = (
        trigger
        or t - last >= (90 if layer <= 5 else 900)
        or (layer <= 5 and prev.get("layer") != layer)
    )
    s.update(saved=t if save else last, reason=reason)
    score = s["score"]
    tiles = s.get("changes", 0)
    with db() as c:
        c.execute(
            """INSERT INTO stats VALUES(?,?,?,1,?,?,?,?) ON CONFLICT(job,phase) DO UPDATE SET
            n=n+1,score=score+excluded.score,sq=sq+excluded.sq,tiles=tiles+excluded.tiles,ts=excluded.ts""",
            (job, m, p, score, score * score, tiles, t),
        )
        if not save:
            return
        c.execute(
            "INSERT INTO samples(job,model,name,phase,layer,ts,score,tiles,reason,pic) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                job,
                m,
                name.split("/")[-1][:160],
                p,
                layer,
                t,
                score,
                tiles,
                reason,
                frame if len(frame) <= 180000 else None,
            ),
        )
        c.execute(
            "DELETE FROM stats WHERE job NOT IN (SELECT job FROM stats GROUP BY job ORDER BY max(ts) DESC LIMIT 250)"
        )
        for reviewed, limit in [(False, 60), (True, 120)]:
            c.execute(
                "DELETE FROM samples WHERE id IN (SELECT id FROM samples WHERE (label IS NOT NULL) = ? ORDER BY id DESC LIMIT -1 OFFSET ?)",
                (reviewed, limit),
            )
        c.execute(
            "UPDATE samples SET pic=NULL WHERE id IN (SELECT id FROM samples WHERE pic IS NOT NULL ORDER BY (label IS NOT NULL) DESC,id DESC LIMIT -1 OFFSET 160)"
        )


def routes(app):
    from flask import Response, abort, jsonify, request

    @app.get("/api/learning")
    def overview():
        with db() as c:
            rows = c.execute(
                "SELECT id,name,layer,ts,score,tiles,reason,label,pic IS NOT NULL AS photo FROM samples ORDER BY id DESC"
            ).fetchall()
            count = c.execute("SELECT count(DISTINCT job) FROM stats").fetchone()[0]
            return jsonify(
                rows=[dict(x) for x in rows], runs=count, labels=sum(bool(x["label"]) for x in rows)
            )

    @app.get("/api/learning/<int:key>/photo")
    def photo(key):
        with db() as c:
            row = c.execute("SELECT pic FROM samples WHERE id=?", (key,)).fetchone()
            if not row or not row[0]:
                abort(404)
            return Response(row[0], mimetype="image/jpeg")

    @app.post("/api/learning/<int:key>")
    def teach(key):
        if (
            not request.is_secure
            or request.host != config.HOST
            or request.headers.get("Origin") != config.ORIGIN
            or request.headers.get("X-Session") is None
        ):
            abort(403)
        if not request.content_length or request.content_length > 128 or not request.is_json:
            abort(400)
        a = request.get_json()
        if (
            not isinstance(a, dict)
            or set(a) != {"label"}
            or a["label"] not in ("good", "lift", "strand", None)
        ):
            abort(400)
        with db() as c:
            row = c.execute("SELECT layer,score FROM samples WHERE id=?", (key,)).fetchone()
            if not row:
                abort(404)
            if row["score"] is None and a["label"] not in ("lift", None):
                abort(400)
            c.execute("UPDATE samples SET label=? WHERE id=?", (a["label"], key))
        return jsonify(saved=True)
