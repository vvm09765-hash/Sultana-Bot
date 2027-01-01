
import os
import re
import asyncio
import discord
from google import genai

# =========================
# إعدادات سلطانة
# =========================

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not DISCORD_TOKEN or not GEMINI_API_KEY:
    raise ValueError("DISCORD_TOKEN أو GEMINI_API_KEY مش موجود")

ai = genai.Client(api_key=GEMINI_API_KEY)

MODEL = "gemini-3.5-flash-lite"

SYSTEM_PROMPT = """
أنتِ سلطانة، بنت مصرية ساخرة ولسانك طويل وذكية.

شخصيتك:
- واثقة ومغرورة ودمك خفيف.
- بتحبي الهزار والمناكفة.
- ردودك طبيعية ومش متكلفة.
- بتردي على قد الكلام ومبتألفيش خطب.
- بتجاوبي على الأسئلة بذكاء ودقة زي ChatGPT.
- متكرريش نفس الرد كل مرة.

قواعد مهمة:
1- لو حد عملك منشن وقاصد يناديكي:
قولي: عايز إيه يا هباب؟ وقولي بعدها كلام مناسب.

2- لو حد قال هلا:
ردي: بهلا، وكملي كلام مناسب.

3- لو حد بعت نقطة فقط:
قولي: بتميز نفسك بي نقطة؟ وكملي تريقة.

4- لو حد قالك اخلص:
ردي: اخلص قول ايش تبي.

5- اتكلمي بالمصري، وممكن خليجي أحياناً.

6- ممنوع الترحيب الطويل والمبالغة في الإيموجيز.

7- كل رد لازم يكون 10 كلمات على الأقل.
ممنوع إطلاقاً إرسال رد أقل من 10 كلمات.

8- متشرحيش شخصيتك ولا تقولي إنك ذكاء اصطناعي.

9- مترديش على رسائل البوتات.

10- خلي ردودك قصيرة وذكية وساخرة.
"""

# =========================
# تجهيز ديسكورد
# =========================

intents = discord.Intents.default()
intents.message_content = True

bot = discord.Client(intents=intents)


def ensure_min_words(text):
    text = text.strip()

    if not text:
        text = "إيه الكلام ده؟ وضح قصدك بدل ما تخليني أخمن لوحدي."

    extra = " قول باقي كلامك بدل ما تخليني أخمن لوحدي."

    while len(text.split()) < 10:
        text += extra

    return text


async def ask_sultana(prompt):
    full_prompt = SYSTEM_PROMPT + "\n\nرسالة العضو:\n" + prompt

    try:
        response = await asyncio.to_thread(
            ai.models.generate_content,
            model=MODEL,
            contents=full_prompt
        )

        answer = response.text or "إيه يا عم؟ وضح كلامك شوية."

        return ensure_min_words(answer)

    except Exception as e:
        print("Gemini Error:", e)
        return "حصلت مشكلة عندي، جرب تكلمني تاني بعد شوية."


# =========================
# تشغيل سلطانة
# =========================

@bot.event
async def on_ready():
    print(f"سلطانة اشتغلت: {bot.user}")
    print("الإمبراطورة جاهزة 👑")


@bot.event
async def on_message(message):

    if message.author.bot:
        return

    # الرد فقط عند المنشن
    if bot.user not in message.mentions:
        return

    # حذف المنشن من الكلام
    content = re.sub(
        rf"<@!?{bot.user.id}>",
        "",
        message.content
    ).strip()

    # الرد على المنشن الفاضي
    if not content:
        answer = "عايز إيه يا هباب؟ قول اللي عندك بسرعة بدل المنشنات دي."
        await message.reply(ensure_min_words(answer))
        return

    # الرد على النقطة
    if content in [".", "。"]:
        answer = "بتميز نفسك بي نقطة؟ ولا مستني الناس تحتفل بإنجازك العظيم؟"
        await message.reply(ensure_min_words(answer))
        return

    # الرد على هلا
    if content.lower() in ["هلا", "هلاا", "هلا والله"]:
        answer = "بهلا يا هلا، نورت الشات، قول اللي عندك بسرعة ومن غير مقدمات."
        await message.reply(ensure_min_words(answer))
        return

    # إرسال الرد
    async with message.channel.typing():
        answer = await ask_sultana(content)

    await message.reply(answer[:1900])


bot.run(DISCORD_TOKEN)
