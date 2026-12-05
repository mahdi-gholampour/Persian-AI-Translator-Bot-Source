"""Environment-based configuration adapted from the original bot settings."""
import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
MEDIA_GROUP_TIMEOUT = 2


def parse_ids(variable):
    value = os.getenv(variable, "")
    return [int(item.strip()) for item in value.split(",") if item.strip()]


ALLOWED_USERS = parse_ids("ALLOWED_USERS")
ALLOWED_CHANNELS = parse_ids("ALLOWED_CHANNELS")
ALLOWED_GROUPS = parse_ids("ALLOWED_GROUPS")
MODEL = os.getenv("MODEL", "gpt-4o-mini")
PROMPT = os.getenv("PROMPT")
