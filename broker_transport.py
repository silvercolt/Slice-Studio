"""Socket transport for an already selected broker and binding."""

import os
import select
import socket

ENDPOINT = "/run/slice-broker/control"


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


def connect(args, source, sink, binding):
    action = args[0]
    with socket.socket(socket.AF_UNIX) as channel:
        channel.connect(ENDPOINT)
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
