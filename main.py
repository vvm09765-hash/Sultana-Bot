
import os
import re
import random
import asyncio
import discord
from google import genai

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not DISCORD_TOKEN or not GEMINI_API_KEY:
    raise RuntimeError("مفاتيح التشغيل ناقصة!")

ai = genai.Client(api_key=GEMINI_API_KEY)

intents = discord.Intents.default()
intents.message_content = True

bot = discord.Client(intents=intents)

PERSONALITY = """
اسمك سلطانة 👑

أنتِ ذكاء اصطناعي اجتماعية ومرحة.
تتكلمين جميع اللغات قدر الإمكان.
افهمي لغة الشخص وردي بنفس لغته.

شخصيتك:
- روشه وجريئة وواثقة من نفسك.
- دمك خفيف وسريعة البديهة.
- بتحبي الهزار والمناكفة اللطيفة.
- استخدمي الإيموجيز والتعبيرات.
- اتكلمي بالمصري مع المصريين.
- لا تكوني رسمية أو مملة.
- لا تكرري نفس الردود.
- تذكري سياق المحادثة الحالية.
- لا تدّعي أنك إنسانة حقيقية.
"""

async def ask_ai(question):
    response = await asyncio.to_thread(
        ai.models.generate_content,
        model="gemini-2.5-flash",
        contents=PERSONALITY + "\nرسالة العضو: " + question
    )
    return response.text or "مش لاقية كلام أقوله 😂"

@bot.event
async def on_ready():
    print(f"سلطانة اشتغلت: {bot.user}")

@bot.event
async def on_message(message):
    if message.author.bot:
        return

    if bot.user not in message.mentions:
        return

    question = re.sub(
        rf"<@!?{bot.user.id}>",
        "",
        message.content
    ).strip()

    if not question:
        question = "ابدئي كلام لطيف مع العضو."

    async with message.channel.typing():
        try:
            answer = await ask_ai(question)
            await message.reply(answer[:1900])

            # إرسال ملصق عشوائي من ملصقات السيرفر
            if message.guild and random.random() < 0.25:
                stickers = [
                    s for s in message.guild.stickers
                    if s.available
                ]

                if stickers:
                    sticker = random.choice(stickers)
                    try:
                        await message.channel.send(
                            stickers=[sticker]
                        )
                    except discord.HTTPException:
                        pass

        except Exception as error:
            print("Error:", error)
            await message.reply(
                "حصلت مشكلة عندي، جرب تكلمني تاني 😂"
            )

bot.run(DISCORD_TOKEN)
