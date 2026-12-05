# Source import notes

The maintained `src/` directory is an asynchronous refactor of the original Telegram translator, with separate configuration, access control, message handling, translation, transcription and response utilities. It preserves the supported text, caption, voice and audio workflows.

Historical YouTube media, video-note conversion and album-handling branches are outside the maintained scope. The OpenRouter configuration variable is not used by the current service. No live credentials, real access IDs, private messages or original translation samples are included.

The expanded offline suite verifies core behavior with fictional inputs and mocked Telegram and OpenAI operations. See [verification](offline-validation.md) for reproduction instructions and the evidence boundary.
