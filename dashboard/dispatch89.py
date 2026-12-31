"""Staged multicolor handoff with explicit local confirmation and per-tool checks."""

import hashlib
import json
import re
import time
import urllib.parse

import multi88

import box42 as box
import guard89 as g
import tracking67 as tracking


def profile(j):
    tools = []
    for i, s in enumerate(j["multi"]["tools"]):
        n = s["slot"]
        g.need(s == box.profile(n), f"Slot {n} profile changed. Restore it or reslice.")
        if s.get("net_g"):
            g.need(j["multi"]["grams"][i] <= s["net_g"], f"Slot {n} reel size is too small.")
        tools.append(
            dict(tool=i, slot=n, rgb=s["rgb"], nozzle=s["nozzle"], purge=240, **box.ids(s))
        )
    return g.schema(tools)


def inspect(j, state, remap=False):
    tools = profile(j)
    g.need(state is not None, "Box unavailable. Refresh Staged.")
    _, raw, _ = state
    g.need(
        raw["print_stats"]["state"] in ("standby", "complete", "cancelled")
        and not raw["pause_resume"]["is_paused"]
        and not raw["virtual_sdcard"]["is_active"]
        and raw["webhooks"]["state"] == "ready",
        "Wait until the printer is idle.",
    )
    for s in j["multi"]["tools"]:
        g.need(
            not box.plan(s, state), "Slot " + str(s["slot"]) + " does not match the saved spool."
        )
    v = raw["save_variables"]["variables"]
    for t in tools:
        k = "slot" + str(t["slot"] - 1)
        if v.get(k) == 2:
            motor = "box_stepper " + k
            raw[motor] = json.loads(box.get("/printer/objects/query?box_stepper%20" + k))["result"][
                "status"
            ][motor]
    return tools, g.mapping(tools, raw, remap)


def pending(jobs, job, describe, state, paths):
    for marker in sorted(
        jobs.glob("*/workspace-stage.json"), key=lambda f: f.stat().st_mtime, reverse=True
    ):
        jid = marker.parent.name
        if not re.fullmatch("[0-9a-f]{32}", jid):
            continue
        if (jobs.parent / "deleted91" / jid).is_file():
            continue
        p = job(jid)
        if (p / "receipt66.json").exists():
            continue
        j = describe(p, [])
        if not j.get("multi") or not j["staged"]:
            continue
        j.update(filename=j["name"], blocked="", canMap=False)
        try:
            tools, seen = inspect(j, state, True)
            j["observed"] = seen
            j["canMap"] = any(
                a != "slot" + str(t["slot"] - 1) for t, a in zip(tools, seen, strict=False)
            )
            g.mapping(tools, state[1])
        except (ValueError, TypeError, KeyError, IndexError) as e:
            j["blocked"] = str(e) or "Unable to confirm all slots."
        yield j


def snapshot(p, j):
    import hardware

    hardware.require_match(p.parent.parent, p)
    g.need(
        hardware.current(p.parent.parent)["profile"] == hardware.STOCK,
        "The connector only supports stock hardware for multicolor transfer.",
    )
    g.need(multi88.staged(p, j), "Stage this multicolor slice again.")
    g.need(
        not (p / "receipt66.json").exists(), "Upload pending or completed. Check the printer first."
    )
    multi88.checked(p / "project.3mf", j["multi"]["project"])
    multi88.checked(p / "output.gcode", j["hash"])
    raw = (p / "output.gcode").read_bytes()
    g.need(hashlib.sha256(raw).hexdigest() == j["hash"], "Saved slice changed.")
    g.check_code(raw, profile(j))
    # Moonraker compatibility. Only add the missing legacy estimate comment.
    if b"; estimated printing time (normal mode)" not in raw:
        match = re.search(
            rb"(?m)^; model printing time: [^;\n]+; total estimated time: ([0-9dhms ]+)$", raw
        )
        g.need(
            match and re.fullmatch(rb"(?:[0-9]+[dhms] ?){1,4}", match[1]),
            "Missing valid QIDI time estimate.",
        )
        raw += b"\n; estimated printing time (normal mode) = " + match[1] + b"\n"
    import previews91

    return previews91.attach(p, raw)


def map_confirmed(p, j, seen):
    snapshot(p, j)
    tools, actual = inspect(j, box.read(), True)
    g.need(actual == seen, "Mappings changed. Refresh the staged review.")
    lines = []
    for t, a in zip(tools, actual, strict=False):
        k = t["tool"]
        idx = t["slot"] - 1
        if a != "slot" + str(idx):
            lines.append(f"SAVE_VARIABLE VARIABLE=value_t{k} VALUE=\"'slot{idx}'\"")
    if lines:
        reply = json.loads(
            box.get(
                "/printer/gcode/script",
                urllib.parse.urlencode({"script": "\n".join(lines)}).encode(),
            )
        )
        g.need(reply.get("result") == "ok", "Mapping result uncertain. Refresh before retrying.")
    inspect(j, box.read())


def send(p, j, call):
    raw = snapshot(p, j)
    tools, _ = inspect(j, box.read())
    sha = hashlib.sha256(raw).hexdigest()
    t = tools[0]
    identity = "plus4-s%d-v%d-f%d-c%d-%s.gcode" % (
        t["slot"],
        t["vendor"],
        t["filament"],
        t["color"],
        p.name,
    )
    paths = [
        x["path"].removeprefix(".cache/")
        for x in json.loads(box.get("/server/files/list?root=gcodes"))["result"]
    ]
    entries = [n for n, x in tracking.index().items() if x["identity"] == identity]
    if entries:
        g.need(len(entries) == 1, "Ambiguous staging record.")
        f = tracking.STAGE / entries[0]
    else:
        f = tracking.publish(
            identity, raw, re.sub(r"(?i)\.3mf$", "", j["name"]), paths, tools89=tools
        )
    g.need(
        f.name not in paths and (tracking.record(f.name) or {}).get("tools89") == tools,
        "Already uploaded or inconsistent staged tools.",
    )
    tracking.confirm(f.name, sha)
    multi88.checked(f, sha)
    inspect(j, box.read())
    receipt = p / "receipt66.json"
    with receipt.open("x") as out:
        json.dump(dict(pending=True, at=int(time.time()), expected=f.name), out)
    result = call(dict(op="send66", staged=f.name, hash=sha, tools89=tools, confirmed=True))
    g.need(
        result.get("verified") is True
        and result.get("filename") == f.name
        and result.get("sha256") == sha
        and result.get("print_started") is False
        and result.get("print_queued") is False,
        "Upload uncertain. Check printer files before retrying.",
    )
    result.update(source_sha256=j["hash"], tools89=tools)
    multi88.write(receipt, result)
    return result
