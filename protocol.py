"""Bounded newline-delimited TCP messages."""
import json
import re
from pathlib import Path
from time import monotonic

MAX_BYTES = 16384
AUDIO_DIR = Path(__file__).resolve().with_name("review-audio")


def audio_path(request_id):
    if not isinstance(request_id, str) or not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise ValueError("Invalid request ID")
    return AUDIO_DIR / f"{request_id}.wav"

def send_message(sock, value):
    data = json.dumps(value, ensure_ascii=False).encode("utf-8") + b"\n"
    if len(data) > MAX_BYTES:
        raise ValueError("Message too large")
    sock.sendall(data)

def receive_message(sock):
    original_timeout = sock.gettimeout()
    deadline = None if original_timeout is None else monotonic() + original_timeout
    data = bytearray()
    try:
        while len(data) < MAX_BYTES:
            if deadline is not None:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError("Message deadline exceeded")
                sock.settimeout(remaining)
            chunk = sock.recv(min(4096, MAX_BYTES - len(data)))
            if not chunk:
                break
            data.extend(chunk)
            if b"\n" in chunk:
                if data.count(b"\n") != 1 or not data.endswith(b"\n"):
                    raise ValueError("Expected one message")
                return json.loads(data)
        raise ValueError("Incomplete or oversized message")
    finally:
        if deadline is not None:
            sock.settimeout(original_timeout)
