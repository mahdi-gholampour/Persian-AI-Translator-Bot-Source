"""Refactored core of the original Telegram translator.

Supports authorized text, photo/document captions, voice and audio.
Album handling, YouTube and video-note conversion are intentionally deferred.
"""
import asyncio
import logging
from io import BytesIO

from telegram.ext import ApplicationBuilder, MessageHandler, filters
import settings
from message_utils import split_message
from services import TranslationService

logger = logging.getLogger(__name__)
MAX_AUDIO_BYTES = 20 * 1024 * 1024
IO_TIMEOUT_SECONDS = 30


async def bounded(operation):
    return await asyncio.wait_for(operation, timeout=IO_TIMEOUT_SECONDS)


def is_authorized(message):
    chat_id = message.chat.id
    user_id = message.from_user.id if message.from_user else None
    chat_type = message.chat.type
    if chat_type == "channel":
        return chat_id in settings.ALLOWED_CHANNELS
    if chat_type in ("group", "supergroup"):
        return chat_id in settings.ALLOWED_GROUPS
    if chat_type == "private":
        return user_id in settings.ALLOWED_USERS
    return False


async def handle_message(update, context):
    message = update.effective_message
    if message is None or not is_authorized(message):
        return
    try:
        service = context.application.bot_data["service"]
        if message.voice or message.audio:
            media = message.voice or message.audio
            size = media.file_size
            if type(size) is not int or size <= 0:
                await message.reply_text("Audio size is unavailable or invalid.")
                return
            if size > MAX_AUDIO_BYTES:
                await message.reply_text("Audio exceeds the configured 20 MB limit.")
                return
            remote = await bounded(context.bot.get_file(media.file_id))
            downloaded = await bounded(remote.download_as_bytearray())
            if not downloaded or len(downloaded) > MAX_AUDIO_BYTES:
                await message.reply_text("Downloaded audio is empty or exceeds the configured limit.")
                return
            data = BytesIO(downloaded)
            data.name = (
                "voice.ogg" if message.voice
                else (message.audio.file_name or "audio.mp3")
            )
            text = await bounded(service.transcribe_audio(data))
        elif message.text or message.caption:
            text = message.text or message.caption
        else:
            await message.reply_text("Send text, a caption, or an audio message.")
            return
        if not isinstance(text, str) or not text.strip():
            await message.reply_text("No translatable text was found.")
            return
        translated = await bounded(service.translate_text(text))
        if not isinstance(translated, str) or not translated.strip():
            raise RuntimeError("Translation service returned no text")
        for chunk in split_message(translated):
            await message.reply_text(chunk)
    except Exception as exc:
        # Avoid logging API responses, user message contents or credentials.
        logger.warning("Message processing failed: %s", type(exc).__name__)
        await message.reply_text("Translation failed. Please try again later.")


def main():
    if not settings.TELEGRAM_BOT_TOKEN or not settings.OPENAI_API_KEY:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN and OPENAI_API_KEY.")
    if not any((settings.ALLOWED_USERS, settings.ALLOWED_GROUPS, settings.ALLOWED_CHANNELS)):
        raise SystemExit("Configure at least one authorized chat or user.")
    logging.basicConfig(level=logging.WARNING)
    app = ApplicationBuilder().token(settings.TELEGRAM_BOT_TOKEN).build()
    app.bot_data["service"] = TranslationService(
        settings.OPENAI_API_KEY, settings.MODEL,
        settings.PROMPT or "Translate the supplied text faithfully into Persian. Return only the translation."
    )
    app.add_handler(MessageHandler(filters.ALL, handle_message))
    app.run_polling()


if __name__ == "__main__":
    main()
