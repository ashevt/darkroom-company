"""Paperclip process adapter. Only the run ID crosses the local socket."""

import os
import socket
import sys
import uuid

if __name__ == "__main__":
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(300)
        client.connect("/run/darkroom-native/dispatch.sock")
        client.sendall(uuid.UUID(os.environ["PAPERCLIP_RUN_ID"]).bytes)
        response = client.recv(4096).decode()
        print(response)
        sys.exit(0 if response.startswith("OK ") else 1)
