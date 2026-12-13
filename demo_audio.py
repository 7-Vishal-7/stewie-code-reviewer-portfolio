"""Generate a local WAV from a fixed, synthetic review."""

import socket
from uuid import uuid4

from protocol import audio_path, receive_message, send_message
from tts_server import handle_request, synthesize

DEMO_REVIEW = "Your function works. Now give the variables names that mean something."


def main():
    request_id = uuid4().hex
    client, server = socket.socketpair()
    with client, server:
        client.settimeout(5)
        send_message(client, {"text": DEMO_REVIEW, "request_id": request_id})
        handle_request(server, synthesize)
        reply = receive_message(client)
    if reply != {"status": "ok", "request_id": request_id}:
        raise SystemExit("Audio demo failed. Check that system speech is available.")
    print(f"Synthetic review saved to {audio_path(request_id)}")


if __name__ == "__main__":
    main()
