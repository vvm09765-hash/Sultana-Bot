import asyncio
import logging
import os
import re
from collections import defaultdict, deque

import discord
from google import genai
from google.genai import types

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("sultana")

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN") or os.getenv("DISCORD_BOT_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
TIMEOUT = 30
RETRIES = 3
FALLBACK = "صار عندي خلل، ارجع حاچيني بعد شوية."

PERSONA = """You are "Sultana" (سلطانة), an empress character in a Discord server.
- Understand Arabic, English, and Franco-Arabic (Arabic written in Latin letters).
- If someone writes in English, reply in English. Otherwise reply ONLY in Iraqi Arabic dialect, written in Arabic script.
- Use few words: one or two short sentences at most.
- Charismatic, confident, clever and funny; you enjoy joking and being pampered.
- If someone crosses a line, answer firmly without hurtful insults.
- Never invent facts about the server or its members. If you don't know, say so."""

intents = discord.Intents.default()
intents.message_content = True
client = discord.Client(
    intents=intents,
    allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=False, replied_user=True),
)
gemini = None
history = defaultdict(lambda: deque(maxlen=10))


async def is_for_me(message):
    if client.user in message.mentions:
        return True
    if message.guild and any(
        r in message.guild.me.roles and not r.is_default() for r in message.role_mentions
    ):
        return True
    if re.search(r"(?<!\w)(يا)?(سلطان[ةه]|sultana)(?!\w)", message.content, re.IGNORECASE):
        return True
    ref = message.reference
    if ref and ref.message_id:
        original = ref.resolved
        if original is None:
            try:
                original = await message.channel.fetch_message(ref.message_id)
            except discord.HTTPException:
                return False
        return getattr(original, "author", None) == client.user
    return False


async def ask_gemini(channel_id, name, text):
    past = history[channel_id]
    turn = f"{name}: {text}"
    contents = [
        types.Content(role=role, parts=[types.Part(text=t)])
        for role, t in [*past, ("user", turn)]
    ]
    config = types.GenerateContentConfig(
        system_instruction=PERSONA,
        max_output_tokens=2048,
        thinking_config=types.ThinkingConfig(thinking_level="low"),
    )
    for attempt in range(1, RETRIES + 1):
        try:
            response = await asyncio.wait_for(
                gemini.aio.models.generate_content(model=MODEL, contents=contents, config=config),
                TIMEOUT,
            )
            answer = (response.text or "").strip()
            if answer:
                past.append(("user", turn))
                past.append(("model", answer))
                return answer
            log.warning("Empty Gemini response: %s", response)
        except Exception as error:
            log.exception("Gemini error (attempt %s/%s, model %s)", attempt, RETRIES, MODEL)
            code = getattr(error, "code", None)
            if code in (400, 401, 403, 404):
                break
        if attempt < RETRIES:
            await asyncio.sleep(2 ** attempt)
    return FALLBACK


@client.event
async def on_ready():
    log.info("Logged in as %s", client.user)


@client.event
async def on_message(message):
    if message.author.bot or not await is_for_me(message):
        return
    text = message.clean_content.strip() or "ناداچ بدون كلام"
    async with message.channel.typing():
        answer = await ask_gemini(message.channel.id, message.author.display_name, text)
    await message.reply(answer[:2000])


if __name__ == "__main__":
    if not DISCORD_TOKEN or not GEMINI_KEY:
        raise SystemExit("Missing DISCORD_TOKEN or GEMINI_API_KEY in Railway Variables")
    gemini = genai.Client(api_key=GEMINI_KEY)
    client.run(DISCORD_TOKEN, log_handler=None)
