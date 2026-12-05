"""Offline behavior tests. Telegram and OpenAI network operations are mocked."""
import asyncio
import os
import sys
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
# Avoid reading real .env values or configured credentials at import time.
with patch("dotenv.load_dotenv"), patch.dict(os.environ, {
    "TELEGRAM_BOT_TOKEN": "", "OPENAI_API_KEY": "", "OPENROUTER_API_KEY": "",
    "ALLOWED_USERS": "", "ALLOWED_GROUPS": "", "ALLOWED_CHANNELS": "",
    "MODEL": "gpt-4o-mini", "PROMPT": "",
}):
    import bot
    import settings
    import services


def message(chat_type="private", chat_id=101, user_id=101, **kwargs):
    values = dict(chat=NS(type=chat_type, id=chat_id),
                  from_user=None if user_id is None else NS(id=user_id),
                  text=None, caption=None, voice=None, audio=None,
                  reply_text=AsyncMock())
    values.update(kwargs)
    return NS(**values)


class AuthorizationTests(unittest.TestCase):
    def setUp(self):
        p = patch.multiple(settings, ALLOWED_USERS=[101], ALLOWED_GROUPS=[-202],
                           ALLOWED_CHANNELS=[-303])
        p.start()
        self.addCleanup(p.stop)

    def test_private_allow_and_deny(self):
        self.assertTrue(bot.is_authorized(message()))
        self.assertFalse(bot.is_authorized(message(user_id=102)))
        self.assertFalse(bot.is_authorized(message(user_id=None)))

    def test_groups_and_supergroups(self):
        for kind in ("group", "supergroup"):
            with self.subTest(kind=kind):
                self.assertTrue(bot.is_authorized(message(kind, -202, 999)))
                self.assertFalse(bot.is_authorized(message(kind, -999, 101)))

    def test_channels_without_sender(self):
        self.assertTrue(bot.is_authorized(message("channel", -303, None)))
        self.assertFalse(bot.is_authorized(message("channel", -999, None)))

    def test_unknown_chat_type_denied(self):
        self.assertFalse(bot.is_authorized(message("unknown")))

    def test_parse_ids(self):
        with patch.dict(os.environ, {"TEST_IDS": " 101, -202, ,303 "}):
            self.assertEqual(settings.parse_ids("TEST_IDS"), [101, -202, 303])
        with patch.dict(os.environ, {"TEST_IDS": "abc"}):
            with self.assertRaises(ValueError):
                settings.parse_ids("TEST_IDS")


class HandlerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        p = patch.multiple(settings, ALLOWED_USERS=[101], ALLOWED_GROUPS=[],
                           ALLOWED_CHANNELS=[])
        p.start()
        self.addCleanup(p.stop)
        self.service = NS(translate_text=AsyncMock(return_value="translated"),
                          transcribe_audio=AsyncMock(return_value="transcribed"))
        self.remote = NS(download_as_bytearray=AsyncMock(return_value=bytearray(b"test audio")))
        self.context = NS(application=NS(bot_data={"service": self.service}),
                          bot=NS(get_file=AsyncMock(return_value=self.remote)))

    async def handle(self, msg):
        await bot.handle_message(NS(effective_message=msg), self.context)

    async def test_missing_and_unauthorized_messages(self):
        await self.handle(None)
        msg = message(user_id=999, text="private content")
        await self.handle(msg)
        self.service.translate_text.assert_not_awaited()
        self.service.transcribe_audio.assert_not_awaited()
        self.context.bot.get_file.assert_not_awaited()
        msg.reply_text.assert_not_awaited()

    async def test_text_translation(self):
        msg = message(text="Hello")
        await self.handle(msg)
        self.service.translate_text.assert_awaited_once_with("Hello")
        msg.reply_text.assert_awaited_once_with("translated")
        self.service.transcribe_audio.assert_not_awaited()

    async def test_caption_translation(self):
        msg = message(caption="Caption only")
        await self.handle(msg)
        self.service.translate_text.assert_awaited_once_with("Caption only")
        msg.reply_text.assert_awaited_once_with("translated")

    async def test_long_translation_preserved(self):
        text = "long response " * 1000
        self.service.translate_text.return_value = text
        msg = message(text="Hello")
        await self.handle(msg)
        parts = [c.args[0] for c in msg.reply_text.await_args_list]
        self.assertGreater(len(parts), 1)
        self.assertEqual("".join(parts), text)
        self.assertTrue(all(0 < len(p) <= 4096 for p in parts))

    async def test_voice_download_transcription_translation(self):
        msg = message(voice=NS(file_id="fake-voice", file_size=10))
        await self.handle(msg)
        self.context.bot.get_file.assert_awaited_once_with("fake-voice")
        self.remote.download_as_bytearray.assert_awaited_once()
        file = self.service.transcribe_audio.await_args.args[0]
        self.assertEqual(file.name, "voice.ogg")
        self.assertEqual(file.getvalue(), b"test audio")
        self.service.translate_text.assert_awaited_once_with("transcribed")
        msg.reply_text.assert_awaited_once_with("translated")

    async def test_audio_filename(self):
        msg = message(audio=NS(file_id="fake-audio", file_size=10, file_name="test.wav"))
        await self.handle(msg)
        self.assertEqual(self.service.transcribe_audio.await_args.args[0].name, "test.wav")
        self.service.translate_text.assert_awaited_once_with("transcribed")
        msg.reply_text.assert_awaited_once_with("translated")

    async def test_oversized_audio_not_downloaded(self):
        msg = message(voice=NS(file_id="fake-voice", file_size=20*1024*1024+1))
        await self.handle(msg)
        self.context.bot.get_file.assert_not_awaited()
        self.service.transcribe_audio.assert_not_awaited()
        self.service.translate_text.assert_not_awaited()
        msg.reply_text.assert_awaited_once_with("Audio exceeds the configured 20 MB limit.")

    async def test_unknown_or_invalid_declared_audio_size(self):
        for size in (None, 0, -1, True):
            with self.subTest(size=size):
                msg = message(voice=NS(file_id="fake-voice", file_size=size))
                await self.handle(msg)
                msg.reply_text.assert_awaited_once_with("Audio size is unavailable or invalid.")
        self.context.bot.get_file.assert_not_awaited()
        self.service.transcribe_audio.assert_not_awaited()

    async def test_actual_download_size_checked_before_transcription(self):
        for data in (bytearray(), bytearray(b"0123456789")):
            with self.subTest(length=len(data)), patch.object(bot, "MAX_AUDIO_BYTES", 8):
                self.remote.download_as_bytearray.return_value = data
                msg = message(voice=NS(file_id="fake-voice", file_size=4))
                await self.handle(msg)
                msg.reply_text.assert_awaited_once_with("Downloaded audio is empty or exceeds the configured limit.")
        self.service.transcribe_audio.assert_not_awaited()
        self.service.translate_text.assert_not_awaited()

    async def test_blank_transcript_or_input_is_not_sent_for_translation(self):
        self.service.transcribe_audio.return_value = "   "
        for msg in (message(text="   "), message(voice=NS(file_id="fake-voice", file_size=4))):
            await self.handle(msg)
            msg.reply_text.assert_awaited_once_with("No translatable text was found.")
        self.service.translate_text.assert_not_awaited()

    async def test_unsupported_content(self):
        msg = message()
        await self.handle(msg)
        msg.reply_text.assert_awaited_once_with("Send text, a caption, or an audio message.")
        self.service.translate_text.assert_not_awaited()

    async def test_translation_failure_does_not_log_message_or_error_detail(self):
        self.service.translate_text.side_effect = RuntimeError("sensitive dummy detail")
        msg = message(text="sensitive dummy input")
        with self.assertLogs(bot.logger, level="WARNING") as logs:
            await self.handle(msg)
        self.assertIn("RuntimeError", " ".join(logs.output))
        self.assertNotIn("sensitive dummy", " ".join(logs.output))
        msg.reply_text.assert_awaited_once_with("Translation failed. Please try again later.")

    async def test_download_failure(self):
        self.context.bot.get_file.side_effect = RuntimeError("dummy failure")
        msg = message(voice=NS(file_id="fake-voice", file_size=10))
        with self.assertLogs(bot.logger, level="WARNING"):
            await self.handle(msg)
        self.service.transcribe_audio.assert_not_awaited()
        self.service.translate_text.assert_not_awaited()
        msg.reply_text.assert_awaited_once_with("Translation failed. Please try again later.")

    async def test_translation_timeout_cancels_wait_and_replies_safely(self):
        cancelled = asyncio.Event()
        async def stall(_text):
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()
        self.service.translate_text.side_effect = stall
        msg = message(text="dummy timeout input")
        with patch.object(bot, "IO_TIMEOUT_SECONDS", .02), self.assertLogs(bot.logger, level="WARNING") as logs:
            await self.handle(msg)
        self.assertTrue(cancelled.is_set())
        self.assertIn("TimeoutError", " ".join(logs.output))
        self.assertNotIn("dummy timeout input", " ".join(logs.output))
        msg.reply_text.assert_awaited_once_with("Translation failed. Please try again later.")

    async def test_download_timeout_stops_before_transcription(self):
        async def stall():
            await asyncio.Event().wait()
        self.remote.download_as_bytearray.side_effect = stall
        msg = message(voice=NS(file_id="fake-voice", file_size=4))
        with patch.object(bot, "IO_TIMEOUT_SECONDS", .02), self.assertLogs(bot.logger, level="WARNING"):
            await self.handle(msg)
        self.service.transcribe_audio.assert_not_awaited()
        self.service.translate_text.assert_not_awaited()
        msg.reply_text.assert_awaited_once_with("Translation failed. Please try again later.")


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.chat = AsyncMock(return_value=NS(choices=[NS(message=NS(content=" translated "))]))
        self.audio = AsyncMock(return_value=NS(text="transcribed"))
        client = NS(chat=NS(completions=NS(create=self.chat)),
                    audio=NS(transcriptions=NS(create=self.audio)))
        p = patch.object(services, "AsyncOpenAI", return_value=client)
        self.factory = p.start()
        self.addCleanup(p.stop)
        self.service = services.TranslationService("dummy-not-a-real-key", "test-model", "Translate")

    async def test_translation_request(self):
        self.assertEqual(await self.service.translate_text("Hello"), "translated")
        self.factory.assert_called_once_with(api_key="dummy-not-a-real-key")
        self.chat.assert_awaited_once_with(model="test-model", messages=[
            {"role": "system", "content": "Translate"},
            {"role": "user", "content": "Hello"}], temperature=0.3)

    async def test_empty_translation_fails(self):
        self.chat.return_value = NS(choices=[NS(message=NS(content=None))])
        with self.assertRaisesRegex(RuntimeError, "no text"):
            await self.service.translate_text("Hello")

    async def test_blank_or_missing_translation_is_rejected(self):
        for choices in ([], [NS(message=NS(content="   "))]):
            with self.subTest(choices=choices):
                self.chat.return_value = NS(choices=choices)
                with self.assertRaisesRegex(RuntimeError, "no text"):
                    await self.service.translate_text("Hello")

    async def test_blank_transcription_is_rejected(self):
        self.audio.return_value = NS(text="  ")
        with self.assertRaisesRegex(RuntimeError, "no text"):
            await self.service.transcribe_audio(BytesIO(b"fake audio"))

    async def test_transcription_request(self):
        file = BytesIO(b"fake audio")
        file.name = "voice.ogg"
        self.assertEqual(await self.service.transcribe_audio(file), "transcribed")
        self.audio.assert_awaited_once_with(model="whisper-1", file=file)


class StartupTests(unittest.TestCase):
    def test_missing_credentials_fail_before_polling(self):
        with patch.multiple(settings, TELEGRAM_BOT_TOKEN=None, OPENAI_API_KEY=None), \
             patch.object(bot, "ApplicationBuilder") as builder:
            with self.assertRaisesRegex(SystemExit, "Set TELEGRAM_BOT_TOKEN"):
                bot.main()
            builder.assert_not_called()

    def test_empty_allowlist_fail_before_polling(self):
        with patch.multiple(settings, TELEGRAM_BOT_TOKEN="dummy", OPENAI_API_KEY="dummy",
                            ALLOWED_USERS=[], ALLOWED_GROUPS=[], ALLOWED_CHANNELS=[]), \
             patch.object(bot, "ApplicationBuilder") as builder:
            with self.assertRaisesRegex(SystemExit, "authorized chat or user"):
                bot.main()
            builder.assert_not_called()


if __name__ == "__main__":
    unittest.main()
