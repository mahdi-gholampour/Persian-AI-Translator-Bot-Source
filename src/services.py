"""Translation and transcription services adapted from the archived utils.py."""
from openai import AsyncOpenAI


class TranslationService:
    def __init__(self, api_key, model, prompt):
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model
        self.prompt = prompt

    async def translate_text(self, text):
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": self.prompt},
                {"role": "user", "content": text},
            ],
            temperature=0.3,
        )
        result = response.choices[0].message.content if response.choices else None
        if not isinstance(result, str) or not result.strip():
            raise RuntimeError("Translation service returned no text")
        return result.strip()

    async def transcribe_audio(self, audio_file):
        response = await self.client.audio.transcriptions.create(
            model="whisper-1", file=audio_file
        )
        result = response.text
        if not isinstance(result, str) or not result.strip():
            raise RuntimeError("Transcription service returned no text")
        return result
