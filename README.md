# 🧠 Stewie Code Reviewer

[![Python CI](https://github.com/7-Vishal-7/stewie-code-reviewer-portfolio/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/7-Vishal-7/stewie-code-reviewer-portfolio/actions/workflows/ci.yml)

A Python desktop prototype that reviews explicitly approved clipboard code in a sarcastic Stewie-inspired style. Groq generates the review. An optional loopback service turns the text into a WAV using the computer's speech engine.

## Try it offline

Use Python 3.11 or newer. From the repository root, run the tests and the synthetic audio demo. Neither reads the clipboard or needs an account, API key, Python dependencies, or model download.

```sh
python -m unittest discover -s tests -v
python demo_audio.py
```

The audio demo uses Windows PowerShell with System.Speech on Windows. On other platforms it uses the optional [eSpeak NG](https://github.com/espeak-ng/espeak-ng) executable when installed. Play the generated WAV from the Git-ignored `review-audio/` folder. The demo uses a fixed synthetic review. The suite can run with no speech engine.

## Optional clipboard review with Groq

1. Create a Python virtual environment and run `python -m pip install -r requirements.txt`.
2. Set `GROQ_API_KEY` and `GROQ_MODEL` for a model enabled on your account. Use the local environment or an untracked `.env` file in the project root. The CLI defaults to the original Llama model when no model is set. Groq currently lists that model as Enterprise. On Linux, configure a clipboard backend if needed. Check model availability and plan terms before making a provider request. [Groq model catalog](https://console.groq.com/docs/models)
3. Copy a synthetic snippet and run `python reviewer.py --text-only`. Answer `y` only if you intend to send the clipboard to Groq.
4. For audio playback, start `python tts_server.py` in another terminal and run `python reviewer.py` without `--text-only`. On Windows, `run_review.bat` is a shortcut for the same CLI after you copy the snippet yourself.

## Data flow and privacy

```mermaid
flowchart LR
    Clip[Clipboard] --> Consent[Explicit confirmation]
    Consent -->|Approved text| Groq[Groq]
    Groq --> Review[Text review]
    Review -->|Optional loopback socket| Speech[System speech]
    Speech --> WAV[Request-specific local WAV]
```

The app sends clipboard content only after explicit approval. Use synthetic or public snippets and keep secrets and confidential code out of the clipboard. The app logs the type of provider errors. Generated text can be printed and audio can persist locally, so remove files after review when appropriate.

The audio server listens on `127.0.0.1:65432` and trusts local processes. It bounds each message and applies a read deadline. Responses are tied to the request ID, and a WAV becomes visible only after a completed write. No hosted service or reusable API credential is needed for audio.

## Project credit

Vishal Balaji created the original reviewer and audio workflow. The portfolio snapshot preserves that work and credits the AI-assisted privacy, reliability, testing, and release changes. It uses system speech voices and includes no voice recording. [Attribution](ATTRIBUTION.md)
