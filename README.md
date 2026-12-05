# Persian AI Translator Bot

A Telegram-based translation assistant for English or other-language text, captions and speech. The maintained Python application separates message authorization, audio handling, translation/transcription adapters and response delivery so that the core behavior can be exercised without sending messages or audio to an external service.

## A message walkthrough

![Actual desktop walkthrough of six fictional message paths](evidence/walkthrough-1280.jpg)

[Mobile capture](evidence/walkthrough-390.jpg) · [Recorded browser evidence](evidence/browser-provenance.json) · [Successful CI](https://github.com/mahdi-gholampour/Persian-AI-Translator-Bot-Source/actions/workflows/offline-verification.yml)

The screenshot is an actual rendered local walkthrough of the asynchronous handler with scripted service responses, not a live Telegram chat or a translation-quality benchmark.

## Follow a message through the application

| Incoming content | Path |
| --- | --- |
| Text or caption | Allowlist → translation → reply chunks |
| Voice or audio | Allowlist → size check → download → transcription → translation → reply |
| Unknown sender/chat | No service call and no reply |
| Invalid media, blank response or unavailable service | Explicit safe failure response |

The offline walkthrough executes the actual asynchronous message handler on six fictional inputs. Scripted adapters return fixed Persian examples; the recorded replies and adapter traces come from the execution, not a manually drawn Telegram conversation.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python tools/offline_walkthrough.py --output outputs/walkthrough
```

Open `outputs/walkthrough/walkthrough.html` for the six paths, or inspect the JSON trace. No service credentials are required.

## Why these boundaries matter

- A user or chat must be authorized before the application accesses message content or invokes services.
- Audio is checked both before downloading and before transcription. The library still downloads into memory; the check is not a streaming transport cap.
- Download, transcription and translation awaitables have a 30-second per-operation timeout. Tests exercise cancellation and ensure a timed-out download does not invoke transcription.
- Long translations preserve their text across reply chunks.
- Exceptions are logged by type, not by message content or upstream error body.

[Message handler](src/bot.py) · [Service adapters](src/services.py) · [Configuration](src/settings.py) · [Offline tests](tests/test_bot_offline.py)

## Run with your own authorized account

```bash
cp -n .env.example .env
chmod 600 .env
# Configure your own credentials and allowed chat IDs locally.
python src/bot.py
```

Only send content you have permission to transmit to Telegram and the configured AI service. Never commit tokens, chat IDs, audio or message history. The integration uses a configurable OpenAI chat model and Whisper transcription. The live services and translation quality are not independently validated by the offline suite.

```bash
python -m unittest discover -s tests -v
```

[Verification history](docs/offline-validation.md) · [Source import](docs/source-import.md) · [Source publication](SOURCE-PUBLICATION.md)
