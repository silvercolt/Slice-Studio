"""Bounded process-local health observations, independent of historical job files."""

import os
import time
import uuid
import threading

INTERVAL = 15


class Observations:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.generation = uuid.uuid4().hex
        self.revision = os.environ.get("STUDIO_REVISION", "local")
        self.lock = threading.Lock()
        self.records = {}

    def finish(self, component, job, result, generation):
        if component not in ("detector", "advisor") or result not in (
            "idle",
            "completed",
            "failed",
            "waiting",
        ):
            raise ValueError("Invalid observation")
        if generation != self.generation:
            return
        with self.lock:
            self.records[component] = (job, result, self.clock())

    def read(self, component, job, active, enabled):
        if not enabled:
            return {"status": "Disabled", "age": None}
        with self.lock:
            record = self.records.get(component)
        if record is None or (active and (not job or job != record[0])):
            return {"status": "Unknown", "age": None}
        _, result, received = record
        age = self.clock() - received
        if age < 0 or age >= 3 * INTERVAL:
            status = "Stale"
        elif result == "failed":
            status = "Check worker"
        elif active:
            status = "Reporting" if result == "completed" else "Waiting"
        else:
            status = "Idle" if result == "idle" else "Waiting"
        return {"status": status, "age": max(0, int(age))}

    def advisory(self, job, enabled):
        if not enabled:
            return {"status": "Disabled", "age": None}
        with self.lock:
            entry = self.records.get("advisor")
        if not entry or entry[0] != job or not job:
            return {"status": "Idle", "age": None}
        age = max(0, int(self.clock() - entry[2]))
        if entry[1] == "waiting":
            status = "Stale" if age >= 3 * INTERVAL else "Waiting"
        elif entry[1] == "failed":
            status = "Check worker"
        else:
            status = "Reporting" if age < 3 * INTERVAL else "Idle"
        return {"status": status, "age": age}

    def report(self, state, enabled, advisor=False):
        active = state.get("mode") == "printing"
        observed = self.read("detector", state.get("controlId"), active, enabled)
        return dict(
            schema=1,
            revision=self.revision,
            generation=self.generation,
            detector=observed,
            advisor=self.advisory(state.get("controlId"), enabled and advisor),
        )


observations = Observations()


def completed(state, result):
    if result.get("misses"):
        outcome = "failed"
    elif "score" in result and result.get("job") and result["job"] == state.get("controlId"):
        outcome = "completed"
    else:
        outcome = "waiting" if state.get("mode") == "printing" else "idle"
    observations.finish("detector", state.get("controlId"), outcome, observations.generation)


def ready(report):
    return (
        report.get("printer") == "Online"
        and report.get("connector") == "Running"
        and report.get("slicer") == "Installed"
        and report.get("profile") == "Present"
        and report.get("detector") in ("Disabled", "Idle", "Reporting")
        and report.get("advisor") in ("Disabled", "Idle", "Reporting")
    )
