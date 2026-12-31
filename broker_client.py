"""Private Unix transport for managed Compose. Native hosts retain their local launcher."""

import os
import target_scope
import select
import socket
import sys
from pathlib import Path

ENDPOINT = "/run/slice-broker/control"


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


def relay(channel, source, sink):
    readers = [channel, source]
    while True:
        readable = select.select(readers, [], [])[0]
        if channel in readable:
            chunk = channel.recv(65536)
            if not chunk:
                return
            sink.write(chunk)
            sink.flush()
        if source in readable:
            data = os.read(source.fileno(), 65536)
            if not data:
                channel.shutdown(socket.SHUT_WR)
                readers.remove(source)
            else:
                channel.sendall(data)


def connect(args, source, sink):
    action = args[0]
    with socket.socket(socket.AF_UNIX) as channel:
        channel.connect(ENDPOINT)
        binding = target_scope.binding()
        fields = [binding, *args] if binding else args
        channel.sendall((" ".join(fields) + "\n").encode())
        if action in ("detector", "advisor"):
            relay(channel, source, sink)
            return
        if action == "bridge":
            channel.sendall(source.read(65537))
        channel.shutdown(socket.SHUT_WR)
        with channel.makefile("rb") as reply:
            if reply.readline(16) != b"OK\n":
                raise RuntimeError("Broker declined operation")
            while chunk := reply.read(65536):
                sink.write(chunk)


if __name__ == "__main__":
    connect(sys.argv[1:], sys.stdin.buffer, sys.stdout.buffer)
