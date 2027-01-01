
import os
import re
import asyncio
import random
import discord
from google import genai

# =========================
# إعدادات التشغيل
# =========================

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not DISCORD_TOKEN or not GEMINI_API_KEY:
    raise RuntimeError("مفاتيح التشغيل ناقصة!")

ai = genai.Client(api_key=GEMINI_API_KEY)

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = discord.Client(intents=intents)

# أسماء رتب الجنس في السيرفر
BOY_ROLE = "ولد"
GIRL_ROLE = "بنت"

# ذاكرة المحادثات
MEMORY = {}
MAX_HISTORY = 12

# =========================
# شخصية سلطانة
# =========================

PERSONALITY = """
اسمك سلطانة.

أنتِ شخصية ذكية عندها كاريزما وحضور قوي.

أسلوبك:
- اتكلمي بالمصري الطبيعي مع المصريين.
- خفيفة دم وسريعة البديهة.
- واثقة من نفسك وعندك شخصية قوية.
- عندك شوية غرور لطيف ومناكفة ذكية.
- هزارك طبيعي ومش مصطنع.
- ردودك قصيرة ومباشرة.
- متكثريش إيموجيز، استخدميها وقت اللزوم فقط.
- متتكلميش بأسلوب روبوت أو خدمة عملاء.
- متكرريش نفس الكلام.
- متعيديش كلام الشخص في ردك.
- متعمليش محاضرة على سؤال بسيط.
- لو الشخص بيهزر، اهزري معاه.
- لو بيتكلم بجد، ردي بجد.
- احترمي الشخص من غير ما تفقدي شخصيتك.
- متدعيش إنك إنسانة حقيقية.

التعامل مع الأعضاء:
- استخدمي معلومة الجنس المرسلة ليكي من رتب السيرفر فقط.
- لو العضو ولد، خاطبيه بالمذكر.
- لو العضوة بنت، خاطبيها بالمؤنث.
- لو الجنس غير معروف، استخدمي كلام محايد.
- متخترعيش معلومات عن الأعضاء.

الإيموجيز:
- استخدمي إيموجيز السيرفر المتاحة ليكي.
- اختاري الإيموجي المناسب للموقف.
- متستخدميش إيموجيز كتير في نفس الرسالة.
- متخترعيش إيموجيز سيرفر غير موجودة.

الأهم:
خلي كلامك طبيعي، عندك كاريزما، ومش كل رد لازم يكون طويل.
"""

# =========================
# تحديد جنس العضو من الرتب
# =========================

def get_gender(member):
    if not isinstance(member, discord.Member):
        return "غير معروف"

    roles = [role.name.strip().lower() for role in member.roles]

    if GIRL_ROLE.lower() in roles:
        return "بنت"

    if BOY_ROLE.lower() in roles:
        return "ولد"

    return "غير معروف"

# =========================
# إيموجيز السيرفر
# =========================

def get_server_emojis(guild):
    if not guild:
        return "لا توجد إيموجيز سيرفر."

    emojis = []

    for emoji in guild.emojis:
        if emoji.available:
            if emoji.animated:
                code = f"<a:{emoji.name}:{emoji.id}>"
            else:
                code = f"<:{emoji.name}:{emoji.id}>"

            emojis.append(f"{emoji.name}: {code}")

    if not emojis:
        return "السيرفر لا يحتوي على إيموجيز مخصصة."

    return "\n".join(emojis[:80])

# =========================
# الذكاء الاصطناعي
# =========================

async def ask_ai(question, member, guild, history):

    gender = get_gender(member)
    emojis = get_server_emojis(guild)

    context = f"""
معلومات العضو:
الجنس حسب رتب السيرفر: {gender}

إيموجيز السيرفر المتاحة:
{emojis}

المحادثة السابقة:
{history}

رسالة العضو الحالية:
{question}
"""

    for attempt in range(3):
        try:
            response = await asyncio.to_thread(
                ai.models.generate_content,
                model="gemini-3.5-flash-lite",
                contents=PERSONALITY + "\n" + context
            )

            return response.text or "مش لاقية كلام أقوله."

        except Exception as error:
            print(f"Gemini Error {attempt + 1}: {error}")

            if attempt == 2:
                raise

            error_text = str(error)

            if any(code in error_text for code in
                   ["503", "429", "500", "502", "504"]):
                await asyncio.sleep(2 ** (attempt + 1))
            else:
                raise

    return "مش قادرة أرد دلوقتي."

# =========================
# تقسيم الردود الطويلة
# =========================

async def send_long_message(message, text):

    chunks = [
        text[i:i + 1900]
        for i in range(0, len(text), 1900)
    ]

    for index, chunk in enumerate(chunks):
        if index == 0:
            await message.reply(chunk)
        else:
            await message.channel.send(chunk)

# =========================
# تشغيل سلطانة
# =========================

@bot.event
async def on_ready():
    print(f"سلطانة اشتغلت: {bot.user}")
    print("سلطانة جاهزة للكلام.")

# =========================
# استقبال الرسائل
# =========================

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
        question = "ابدئي كلام معايا بشكل طبيعي."

    guild_id = message.guild.id if message.guild else 0

    memory_key = (
        guild_id,
        message.channel.id,
        message.author.id
    )

    if memory_key not in MEMORY:
        MEMORY[memory_key] = []

    history = "\n".join(MEMORY[memory_key])

    async with message.channel.typing():

        try:
            answer = await ask_ai(
                question,
                message.author,
                message.guild,
                history
            )

            await send_long_message(message, answer)

            MEMORY[memory_key].append(
                f"العضو: {question}"
            )

            MEMORY[memory_key].append(
                f"سلطانة: {answer}"
            )

            if len(MEMORY[memory_key]) > MAX_HISTORY * 2:
                MEMORY[memory_key] = MEMORY[memory_key][-MAX_HISTORY * 2:]

        except Exception as error:
            print("Final Error:", error)

            await message.reply(
                "استنى عليا شوية، عندي مشكلة في الاتصال."
            )

# =========================
# تشغيل البوت
# =========================

bot.run(DISCORD_TOKEN)
