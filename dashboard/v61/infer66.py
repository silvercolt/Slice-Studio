import logging
import studio_config as config

"""One network-isolated copy of the existing image per active job."""
import hashlib
import json
import os
import select
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IMAGE = config.DETECTOR


class Detector:
    def __init__(self, name="qidi-vision-worker"):
        self.name = name
        self.process = None
        self.ready = False
        self.retry = 0
        self.since = 0

    def close(self, delay=0):
        proc, self.process = self.process, None
        self.ready = False
        self.retry = time.monotonic() + delay
        if proc is not None:
            try:
                proc.stdin.close()
                proc.wait(timeout=1)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    proc.terminate()
                except OSError:
                    logging.debug("Worker already exited")
            finally:
                proc.stdout.close()

    def start(self):
        if self.process is not None:
            if self.process.poll() is not None or (
                not self.ready and time.monotonic() - self.since > 180
            ):
                self.close(35)
            return
        if time.monotonic() < self.retry:
            return
        self.retry = time.monotonic() + 35
        self.since = time.monotonic()
        self.process = subprocess.Popen(
            [
                "docker",
                "run",
                "--rm",
                "-i",
                "--name",
                self.name,
                "--network=none",
                "--read-only",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--pids-limit=48",
                "--memory=1500m",
                "--cpus=2",
                "--pull=never",
                "--user=65534:65534",
                "--entrypoint=python",
                "-v",
                str(ROOT / "stream66.py") + ":/stream66.py:ro",
                "-v",
                str(ROOT / "model/detect.py") + ":/detect.py:ro",
                IMAGE,
                "-Bu",
                "/stream66.py",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            bufsize=0,
        )
        os.set_blocking(self.process.stdin.fileno(), False)
        os.set_blocking(self.process.stdout.fileno(), False)

    def _read(self, deadline):
        buf = bytearray()
        fd = self.process.stdout.fileno()
        while len(buf) < 4096:
            if not select.select([fd], [], [], max(0, deadline - time.monotonic()))[0]:
                raise TimeoutError("Detector timed out")
            b = os.read(fd, 4096)
            if not b:
                raise ValueError("Detector exited")
            buf.extend(b)
            if buf.endswith(b"\n"):
                return json.loads(buf)
        raise ValueError("Bad detector output")

    def warm(self):
        self.start()
        if self.process is None:
            return False
        if self.ready:
            return True
        if not select.select([self.process.stdout], [], [], 0)[0]:
            return False
        try:
            if self._read(time.monotonic() + 1) != {"ready": True}:
                raise ValueError("Unexpected worker")
            self.ready = True
            return True
        except Exception:
            self.close(30)
            raise

    def predict(self, frame):
        if not self.ready or not 1000 < len(frame) <= 4194304:
            raise ValueError("Detector unavailable")
        deadline = time.monotonic() + 12
        try:
            buf = memoryview(
                len(frame).to_bytes(4, "big")
                + getattr(self, "track_id", "").encode("ascii")[:64].ljust(64)
                + frame
            )
            fd = self.process.stdin.fileno()
            while buf:
                if not select.select([], [fd], [], max(0, deadline - time.monotonic()))[1]:
                    raise TimeoutError("Busy detector")
                sent = os.write(fd, buf[:65536])
                if not sent:
                    raise ValueError("Detector closed")
                buf = buf[sent:]
            r = self._read(deadline)
            if (
                r.pop("digest") != hashlib.sha256(frame).hexdigest()
                or r["size"] != [640, 480]
                or not 0 <= r["score"] <= 1
                or time.monotonic() > deadline
            ):
                raise ValueError("Invalid detector output")
            return r
        except Exception:
            self.close(30)
            raise


worker = Detector()
