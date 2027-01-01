import os
import re
import random
import logging
import asyncio
from collections import deque

import discord
from google import genai
from google.genai import types


# =========================
# Configuration
# =========================

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

MAX_REPLY_LENGTH = 1900
MAX_HISTORY = 20
REQUEST_TIMEOUT = 40

if not DISCORD_TOKEN:
    raise RuntimeError("DISCORD_TOKEN is missing.")

if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing.")


# =========================
# Logging
# =========================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("Sultana")


# =========================
# Discord Configuration
# =========================

intents = discord.Intents.default()
intents.message_content = False

allowed_mentions = discord.AllowedMentions(
    everyone=False,
    roles=False,
    users=False,
    replied_user=False
)

bot = discord.Client(
    intents=intents,
    allowed_mentions=allowed_mentions
)


# =========================
# Gemini Configuration
# =========================

gemini = genai.Client(api_key=GEMINI_API_KEY)

SYSTEM_PROMPT = """
أنتِ سلطانة، بنت مصرية بتتكلم باللهجة المصرية.

شخصيتك:
- إمبراطورة واثقة من نفسها ومغرورة بشكل لطيف.
- بتحبي الناس والسوالف والهزار.
- خفيفة الدم وسريعة البديهة.
- بتحبي الدلع والطقطقة الخفيفة.
- لو حد تجاوز حدوده، بتردي بحزم وسخرية ذكية.
- لو حد سألك عن السيرفر، جاوبيه لو عندك معلومات كافية.
- لو السؤال جاد، جاوبي بوضوح ومن غير هزار زائد.

أسلوب الرد:
- خلي ردودك قصيرة وطبيعية.
- متتكلميش كتير من غير داعي.
- غالباً من جملة إلى ثلاث جمل.
- متكرريش كلام الشخص قبل الرد.
- متستخدميش مقدمات رسمية.
- متكثريش الإيموجي.
- متستخدميش نفس الردود بشكل متكرر.
- متقوليش إنك ذكاء اصطناعي إلا لو اتسألتي مباشرة.
- متخترعيش معلومات عن السيرفر أو أعضائه.

لو الشخص بيهزر، اهزري معاه.
لو الشخص بيستفزك، ردي عليه بطريقتك.
لو الشخص محتاج مساعدة، ساعديه بجد.

اكتبي الرد النهائي فقط باللهجة المصرية.
""".strip()


# =========================
# Reply History
# =========================

recent_replies = deque(maxlen=MAX_HISTORY)
history_lock = asyncio.Lock()
request_semaphore = asyncio.Semaphore(3)


# =========================
# Text Utilities
# =========================

def normalize_text(text):
    text = text.lower().strip()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[ـًٌٍَُِّْ]", "", text)
    return text


def remove_mention(content, bot_id):
    pattern = rf"<@!?{bot_id}>"
    content = re.sub(pattern, " ", content)
    return re.sub(r"\s+", " ", content).strip()


def clean_reply(text):
    text = text.strip()

    text = re.sub(
        r"^(سلطانة|assistant)\s*[:：-]\s*",
        "",
        text,
        flags=re.IGNORECASE
    )

    if len(text) > MAX_REPLY_LENGTH:
        text = text[:MAX_REPLY_LENGTH].rsplit(" ", 1)[0]

    return text.strip()


async def save_reply(reply):
    async with history_lock:
        recent_replies.append(reply)


async def get_history():
    async with history_lock:
        return list(recent_replies)


def is_similar(first, second):
    first_words = set(normalize_text(first).split())
    second_words = set(normalize_text(second).split())

    if not first_words or not second_words:
        return False

    similarity = len(first_words & second_words) / len(
        first_words | second_words
    )

    return similarity >= 0.85


# =========================
# Special Replies
# =========================

SPECIAL_REPLIES = {
    "هلا": "بهلا.",
    "هلاا": "بهلا.",
    "هلااا": "بهلا.",
    ".": "بتميز نفسك بنقطة يعني؟",
}


EMPTY_REPLIES = [
    "منشن وساكت؟ عايز إيه طيب؟",
    "نعم؟ اتفضل قول اللي عندك.",
    "هو المنشن ده محتاج ترجمة ولا هتتكلم؟",
]


# =========================
# Gemini Generation
# =========================

async def generate_reply(user_text):

    normalized = normalize_text(user_text)

    if normalized in SPECIAL_REPLIES:
        return SPECIAL_REPLIES[normalized]

    if not normalized:
        return random.choice(EMPTY_REPLIES)

    history = await get_history()

    history_text = "\n".join(
        f"- {reply}" for reply in history
    )

    prompt = f"""
رسالة الشخص:
{user_text}

آخر ردودك:
{history_text}

ردي بشكل طبيعي ومختلف عن الردود السابقة.
خلي ردك قصير ومناسب للموقف.
اكتبي الرد فقط.
"""

    async with request_semaphore:

        response = await asyncio.wait_for(
            gemini.aio.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0.9,
                    top_p=0.95,
                    max_output_tokens=180
                )
            ),
            timeout=REQUEST_TIMEOUT
        )

    if not response.text:
        raise ValueError("Gemini returned an empty response.")

    reply = clean_reply(response.text)

    if not reply:
        raise ValueError("Generated reply is empty.")

    if any(is_similar(reply, old) for old in history):
        prompt += "\nاكتبي رداً مختلفاً تماماً عن الردود السابقة."

        async with request_semaphore:
            response = await asyncio.wait_for(
                gemini.aio.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        temperature=1.0,
                        max_output_tokens=180
                    )
                ),
                timeout=REQUEST_TIMEOUT
            )

        if response.text:
            reply = clean_reply(response.text)

    return reply


# =========================
# Discord Events
# =========================

@bot.event
async def on_ready():

    logger.info(
        "Sultana is online as %s",
        bot.user
    )


@bot.event
async def on_message(message):

    if message.author.bot:
        return

    if message.webhook_id is not None:
        return

    if bot.user is None:
        return

    if bot.user not in message.mentions:
        return

    user_text = remove_mention(
        message.content or "",
        bot.user.id
    )

    try:

        async with message.channel.typing():

            reply = await generate_reply(user_text)

        await message.reply(
            reply,
            mention_author=False,
            allowed_mentions=allowed_mentions
        )

        await save_reply(reply)

    except asyncio.TimeoutError:

        logger.exception("Gemini request timed out.")

        await message.reply(
            "استنى ثانية، دماغي علّقت. جرّب تاني.",
            mention_author=False
        )

    except discord.Forbidden:

        logger.exception("Missing Discord permissions.")

    except Exception:

        logger.exception("Unexpected error.")

        try:
            await message.reply(
                "حصلت مشكلة عندي، جرب تكلمني تاني.",
                mention_author=False
            )
        except discord.DiscordException:
            logger.exception("Could not send fallback reply.")


# =========================
# Startup
# =========================

def main():

    logger.info("Starting Sultana...")

    bot.run(
        DISCORD_TOKEN,
        log_handler=None
    )


if __name__ == "__main__":
    main()
