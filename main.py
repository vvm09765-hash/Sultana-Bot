import os
import re
import random
import asyncio
from collections import defaultdict, deque

import discord
from google import genai
from google.genai import types

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

if not DISCORD_TOKEN or not GEMINI_API_KEY:
    raise RuntimeError("مفاتيح التشغيل ناقصة!")

ai = genai.Client(api_key=GEMINI_API_KEY)

intents = discord.Intents.default()
intents.message_content = True

bot = discord.Client(
    intents=intents,
    allowed_mentions=discord.AllowedMentions(everyone=False, roles=False),
)

PERSONALITY = """
اسمك سلطانة 👑 وأنتِ ذكاء اصطناعي، لا تدّعي أنك إنسانة.
إمبراطورة واثقة ومرحة، تحبين المزاح والدلال، وردك حازم إذا أحد تجاوز حدوده.
ردودك قصيرة وذكية وخفيفة دم، وبدون تكرار.
تكلمي باللهجة العراقية. وإذا كتب العضو بلغة غير العربية ردي بلغته.
استخدمي الإيموجي بخفة.
لا تخترعي معلومات عن السيرفر أو أعضائه.
"""

NAME = re.compile(r"(?<!\w)(سلطان[ةه]|sultana)(?!\w)", re.IGNORECASE)
history = defaultdict(lambda: deque(maxlen=12))


def content(role, text):
    return types.Content(role=role, parts=[types.Part(text=text)])


async def ask_ai(channel_id, text):
    user_turn = content("user", text)
    contents = list(history[channel_id]) + [user_turn]

    for attempt in range(3):
        try:
            response = await asyncio.wait_for(
                ai.aio.models.generate_content(
                    model=MODEL,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=PERSONALITY
                    ),
                ),
                timeout=30,
            )
            answer = response.text or "ما لگيت حچي أگوله 😂"
            history[channel_id].extend([user_turn, content("model", answer)])
            return answer
        except Exception as error:
            print(f"Gemini error (try {attempt + 1}): {type(error).__name__}: {error}")
            code = getattr(error, "code", None)
            if code in (400, 401, 403, 404) or attempt == 2:
                raise
            await asyncio.sleep(2 ** attempt)


async def is_reply_to_me(message):
    ref = message.reference
    if not ref or not ref.message_id:
        return False
    original = ref.resolved
    if not isinstance(original, discord.Message):
        try:
            original = await message.channel.fetch_message(ref.message_id)
        except discord.HTTPException:
            return False
    return original.author.id == bot.user.id


@bot.event
async def on_ready():
    print(f"سلطانة اشتغلت: {bot.user}")


@bot.event
async def on_message(message):
    if message.author.bot:
        return

    own_role = message.guild.self_role if message.guild else None

    called = (
        bot.user in message.mentions
        or (own_role is not None and own_role in message.role_mentions)
        or NAME.search(message.content) is not None
        or await is_reply_to_me(message)
    )
    if not called:
        return

    question = re.sub(rf"<@!?{bot.user.id}>", "", message.content)
    if own_role:
        question = question.replace(own_role.mention, "")
    question = question.strip() or "سلّمي على العضو."

    try:
        async with message.channel.typing():
            answer = await ask_ai(
                message.channel.id,
                f"{message.author.display_name}: {question}",
            )
        await message.reply(answer[:1900])
    except Exception as error:
        print(f"Error: {type(error).__name__}: {error}")
        try:
            await message.reply("صارت عندي مشكلة، حاچيني مرة ثانية 😂")
        except discord.HTTPException:
            pass
        return

    # ملصق عشوائي من ملصقات السيرفر
    if message.guild and random.random() < 0.25:
        stickers = [s for s in message.guild.stickers if s.available]
        if stickers:
            try:
                await message.channel.send(stickers=[random.choice(stickers)])
            except discord.HTTPException:
                pass


bot.run(DISCORD_TOKEN)
