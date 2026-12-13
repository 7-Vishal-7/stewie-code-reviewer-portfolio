import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from protocol import audio_path, receive_message, send_message

WINDOWS_SPEECH = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
$speech = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $speech.SetOutputToWaveFile($env:STEWIE_WAV_OUTPUT)
    $speech.Speak([Console]::In.ReadToEnd())
} finally {
    $speech.Dispose()
}
"""


def synthesize(text, output):
    kwargs = {}
    if sys.platform == "win32":
        command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_SPEECH]
        kwargs["env"] = {
            key: value for key, value in os.environ.items() if key != "GROQ_API_KEY"
        } | {"STEWIE_WAV_OUTPUT": str(output)}
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        executable = shutil.which("espeak-ng")
        if executable is None:
            raise RuntimeError("Install eSpeak NG to enable audio on this platform")
        command = [executable, "-b", "1", "--stdin", "-w", str(output)]
    subprocess.run(
        command, input=text.encode("utf-8"), stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, timeout=60, check=True, **kwargs,
    )
    if not output.is_file() or output.stat().st_size <= 44:
        raise RuntimeError("Speech engine produced no audio")


def handle_request(conn, generate_audio):
    conn.settimeout(15)
    try:
        request = receive_message(conn)
        if not isinstance(request, dict):
            raise ValueError("Invalid request")
        text = request.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > 4000:
            raise ValueError("Invalid text")
        request_id = request.get("request_id")
        output = audio_path(request_id)
        output.parent.mkdir(exist_ok=True)
        with NamedTemporaryFile(dir=output.parent, suffix=".wav", delete=False) as file:
            temporary = Path(file.name)
        try:
            generate_audio(text, temporary)
            temporary.replace(output)
        finally:
            temporary.unlink(missing_ok=True)
        send_message(conn, {"status": "ok", "request_id": request_id})
    except Exception as exc:
        print(f"TTS request failed: {type(exc).__name__}")
        try:
            send_message(conn, {"status": "error"})
        except OSError:
            pass


def main():
    if sys.platform != "win32" and shutil.which("espeak-ng") is None:
        raise SystemExit("Install eSpeak NG before starting the local audio server.")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 65432))
        server.listen()
        print("TTS ready on localhost:65432")
        while True:
            conn, _ = server.accept()
            with conn:
                handle_request(conn, synthesize)

if __name__ == "__main__":
    main()
