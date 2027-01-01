"""Private Unix transport for managed Compose. Native hosts retain their local launcher."""

import os
import target_scope
import broker_transport
import sys
from pathlib import Path


def managed():
    return os.environ.get("STUDIO_BROKER") == "1"


def command(operation, native, job=None):
    if not managed():
        if target_scope.printer():
            raise ValueError("A named printer requires its own broker")
        return native
    args = [sys.executable, str(Path(__file__).resolve()), operation]
    if job is not None:
        args.append(job.name if operation == "slice" else job.parent.name)
    return args


def connect(args, source, sink):
    broker_transport.connect(args, source, sink, target_scope.binding())


if __name__ == "__main__":
    connect(sys.argv[1:], sys.stdin.buffer, sys.stdout.buffer)
