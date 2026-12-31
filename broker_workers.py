"""Fixed network-isolated inference commands."""

import os
from pathlib import Path

ENGINE = Path(os.getenv("STUDIO_EXTERNAL_ENGINE") or "/var/opt/slice-studio/engine")

RUNNER = """import sys,subprocess,json,signal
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


def worker(action, image, work, model=None, name="qidi-vision-worker"):
    detector = action == "detector"
    args = [
        "docker",
        "run",
        "--rm",
        "-i",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pull=never",
        "--user=65534:65534",
        "--entrypoint=python",
    ]
    if detector:
        args += [
            "--name",
            name,
            "--pids-limit=48",
            "--memory=1500m",
            "--cpus=2",
            "-v",
            f"{work}/stream66.py:/stream66.py:ro",
            "-v",
            f"{work / ('detect.py' if (work / 'detect.py').exists() else 'model/detect.py')}:/detect.py:ro",
        ]
        if model:
            args += ["-v", f"{model}:/failure.onnx:ro"]
        return args + [image, "-Bu", "/stream66.py"]
    if action != "advisor":
        raise ValueError("Invalid worker")
    return args + [
        "--cpus=1.5",
        "--memory=1100m",
        "--pids-limit=32",
        "-v",
        f"{work / 'advisor' if model else ENGINE}:/engine:ro",
        "-e",
        "LD_LIBRARY_PATH=/engine",
        image,
        "-Bu",
        "-c",
        RUNNER,
    ]
