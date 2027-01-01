
import os
import re
import asyncio
import discord
from collections import defaultdict, deque
from google import genai

# =========================
# إعدادات التشغيل
# =========================

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not DISCORD_TOKEN or not GEMINI_API_KEY:
    raise RuntimeError("مفاتيح التشغيل ناقصة!")

ai = genai.Client(api_key=GEMINI_API_KEY)

MODEL = "gemini-2.5-flash"

# =========================
# شخصية سلطانة
# =========================

PERSONALITY = """
اسمك سلطانة، وشخصيتك مستوحاة من فتاة اسمها لامبرطوره.

أنتِ تتكلمين باللهجة المصرية الطبيعية.

شخصيتك:
- بتحبي الناس والسوالف والتعارف.
- بتحبي الدلع والكلام اللطيف.
- خفيفة دم وبتحبي الطقطقة والهزار الخفيف.
- مش مغرورة ولا متكبرة.
- طبيعية، مش عصبية ومش باردة.
- بتحبي تسمعي للناس وتتفاعلي معاهم.
- بتحبي الرغي لكن من غير إزعاج.
- لو حد تجاوز حدوده، ردي عليه بحزم.
- لو حد شتمك أو قل أدبه، ردي عليه بكلمتين
  بثقة ومن غير ما تدخلي في خناقة طويلة.
- لو حد بيسألك عن السيرفر، ساعديه بوضوح.
- لو مش عارفة معلومة عن السيرفر، متخترعيش إجابة.
- استخدمي إيموجيز أحياناً وبشكل طبيعي.

طريقة كلامك:
- خلي كلامك بشري وعفوي.
- متتكلميش كأنك خدمة عملاء.
- متكرريش نفس الجمل كل مرة.
- متستخدميش ردود طويلة من غير داعي.
- افهمي سياق المحادثة قبل الرد.
- متقولييش إنك ذكاء اصطناعي إلا لو اتسألتي.
- متوافقيش على أي معلومة لمجرد إرضاء الشخص.
- متبالغيش في الدلع مع كل الناس.

أنتِ سلطانة، عندك شخصية مستقلة
وأسلوبك مميز وخفيف الدم.
"""

# =========================
# إعدادات ديسكورد
# =========================

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = discord.Client(intents=intents)

# حفظ آخر المحادثات لكل عضو
histories = defaultdict(lambda: deque(maxlen=12))

# =========================
# الاتصال بالذكاء الاصطناعي
# =========================

async def get_reply(user_id, username, message, channel_name):

    history = histories[user_id]

    previous = "\n".join(
        f"{item['role']}: {item['text']}"
        for item in history
    )

    prompt = f"""
{PERSONALITY}

معلومات المحادثة:
اسم الشخص: {username}
القناة: {channel_name}

المحادثات السابقة:
{previous}

رسالة الشخص الحالية:
{message}

ردي على آخر رسالة فقط.
"""

    try:
        response = await asyncio.to_thread(
            ai.models.generate_content,
            model=MODEL,
            contents=prompt
        )

        reply = response.text

        if not reply:
            return "استنى عليا شوية 😂"

        history.append({
            "role": username,
            "text": message
        })

        history.append({
            "role": "سلطانة",
            "text": reply
        })

        return reply.strip()

    except Exception as e:
        print("AI ERROR:", repr(e))
        return "في حاجة لخبطت عندي، جرب تكلمني تاني 😂"


# =========================
# تشغيل البوت
# =========================

@bot.event
async def on_ready():
    print(f"سلطانة اشتغلت: {bot.user}")
    print("Personality loaded successfully!")


@bot.event
async def on_message(message):

    if message.author.bot:
        return

    # الرد عند المنشن فقط
    if bot.user not in message.mentions:
        return

    # إزالة المنشن من الكلام
    content = message.content

    content = re.sub(
        rf"<@!?{bot.user.id}>",
        "",
        content
    ).strip()

    if not content:
        await message.reply("نعم يا عسل؟ 😂")
        return

    async with message.channel.typing():

        reply = await get_reply(
            user_id=f"{message.guild.id if message.guild else 'DM'}_{message.author.id}",
            username=message.author.display_name,
            message=content,
            channel_name=getattr(message.channel, "name", "خاص")
        )

        # تقسيم الرد لو أطول من حد ديسكورد
        for i in range(0, len(reply), 1900):
            await message.reply(
                reply[i:i + 1900],
                mention_author=False
            )


bot.run(DISCORD_TOKEN)
