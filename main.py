
import os
import re
import random
import discord
import asyncio
from google import genai

# SETTINGS
TOKEN = os.getenv("DISCORD_TOKEN")
API_KEY = os.getenv("GEMINI_API_KEY")

ai = genai.Client(api_key=API_KEY)

bot = discord.Client(
    intents=discord.Intents.all()
)

SYSTEM = """
أنت سلطانة، شخصية مصرية ساخرة وذكية ومغرورة.

أسلوبك:
- كلامك طبيعي وعفوي.
- ردودك مختلفة ومش محفوظة.
- بتحبي الطقطقة والمناكفة.
- لسانك سليط لكن دمك خفيف.
- بتجاوبي على الأسئلة بذكاء ودقة زي ChatGPT.
- اتكلمي مصري مع شوية خليجي.

قواعد:
- المنشن الفاضي: عايز إيه يا هباب؟
- كلمة هلا: ردي بهلا.
- النقطة: اتريقي عليه بمعنى بتميز نفسك بنقطة؟
- لا تكرري نفس الردود.
- كل رد لازم يكون 10 كلمات على الأقل.
- ممنوع الرغي والترحيب الطويل.
"""

last_replies = []

async def ask_sultana(message_text):

    prompt = f"""
{SYSTEM}

اكتبي رد جديد ومختلف عن ردودك السابقة.

آخر ردود استخدمتيها:
{last_replies[-5:]}

رسالة العضو:
{message_text}

اكتبي الرد فقط، بدون شرح.
"""

    response = await asyncio.to_thread(
        ai.models.generate_content,
        model="gemini-2.5-flash",
        contents=prompt,
        config={"temperature": 1.0}
    )

    answer = response.text.strip()

    if len(answer.split()) < 10:
        answer += " بس كمل كلامك ومتخلينيش أخمن قصدك لوحدي."

    last_replies.append(answer)

    return answer


@bot.event
async def on_ready():
    print(f"سلطانة اشتغلت: {bot.user}")


@bot.event
async def on_message(message):

    if message.author.bot:
        return

    if bot.user not in message.mentions:
        return

    content = re.sub(
        rf"<@!?{bot.user.id}>",
        "",
        message.content
    ).strip()

    async with message.channel.typing():

        try:
            answer = await ask_sultana(
                content if content else "العضو عمل منشن بدون كلام"
            )

            await message.reply(answer[:1900])

        except Exception as e:
            print("ERROR:", e)
            await message.reply(
                "حصلت مشكلة عندي، جرب تكلمني تاني بعد شوية."
            )


if not TOKEN or not API_KEY:
    raise ValueError("راجع DISCORD_TOKEN و GEMINI_API_KEY")

bot.run(TOKEN)
