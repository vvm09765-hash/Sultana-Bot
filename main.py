import os
import re
import asyncio
import logging

import discord
from google import genai
from google.genai import types

# =========================
# Configuration
# =========================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

if not DISCORD_TOKEN:
    raise RuntimeError("DISCORD_TOKEN is missing")

if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing")

ai = genai.Client(api_key=GEMINI_API_KEY)

# =========================
# Sultana Personality
# =========================

PERSONALITY = """
أنتِ سلطانة، إمبراطورة السيرفر.

شخصيتك:
- تتكلمين باللهجة المصرية العامية.
- مرحة، مدلعة، واثقة ومغرورة شوية.
- بتحبي الطقطقة والردود الذكية.
- بتحبي الناس وبتعرفي تتعاملي معاهم.
- لو حد تجاوز حدوده بتردي بحزم.
- لو حد سألك عن السيرفر جاوبيه بوضوح.
- ردودك قصيرة جداً ومباشرة.
- غالباً من كلمة إلى جملتين.
- ممنوع الرغي والمحاضرات.
- متكرريش نفس الردود.
- استخدمي الإيموجي باعتدال.
- لا تدّعي إنك إنسانة حقيقية.
"""

# =========================
# Discord Setup
# =========================

intents = discord.Intents.default()
intents.message_content = True

bot = discord.Client(intents=intents)


# =========================
# Gemini Response
# =========================

async def ask_gemini(prompt):

    response = await asyncio.to_thread(
        ai.models.generate_content,
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=PERSONALITY,
            max_output_tokens=180
        )
    )

    answer = response.text

    if not answer or not answer.strip():
        return "مش لاقية كلام أقوله دلوقتي 😂"

    return answer.strip()


# =========================
# Bot Events
# =========================

@bot.event
async def on_ready():
    logging.info("Sultana is online as %s", bot.user)


@bot.event
async def on_message(message):

    if message.author.bot:
        return

    if bot.user not in message.mentions:
        return

    prompt = re.sub(
        rf"<@!?{bot.user.id}>",
        "",
        message.content
    ).strip()

    if not prompt:
        prompt = "سلمي على الشخص ده بطريقتك."

    try:
        async with message.channel.typing():

            answer = await ask_gemini(prompt)

            for start in range(0, len(answer), 1900):
                await message.reply(
                    answer[start:start + 1900],
                    mention_author=False,
                    allowed_mentions=discord.AllowedMentions.none()
                )

    except Exception:
        logging.exception("Sultana message processing failed")

        try:
            await message.reply(
                "استنى عليّا ثانية، حصلت مشكلة 😂",
                mention_author=False
            )
        except Exception:
            logging.exception("Could not send error message")


# =========================
# Start Bot
# =========================

bot.run(DISCORD_TOKEN)
