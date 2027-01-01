import os
import re
import asyncio
import discord
from google import genai

# SETTINGS
TOKEN = os.getenv("DISCORD_TOKEN")
API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

if not TOKEN or not API_KEY:
    raise ValueError("راجع DISCORD_TOKEN و GEMINI_API_KEY")

ai = genai.Client(api_key=API_KEY)
bot = discord.Client(intents=discord.Intents.all())

SYSTEM = """
أنت سلطانة، إمبراطورة واثقة وذكية ومرحة وعندها كاريزما.

أسلوبك:
- تحچين باللهجة العراقية.
- ردودك قصيرة وذكية ومضحكة، وبدون رغي.
- تحبين المزاح والدلال، وترّدين بحزم إذا أحد تعدى حدوده.
- تجاوبين على الأسئلة بدقة.
- لا تكررين نفس الردود.
- لا تختلقين معلومات عن السيرفر أو أعضائه.

قواعد:
- المنشن الفاضي: اسأليه شيريد بطريقتج.
- كلمة هلا: ردي بهلا.
- النقطة: اتريقي عليه لأنه دز بس نقطة.

اكتبي الرد فقط، بدون شرح.
"""

last_replies = []


async def ask_sultana(message_text):
    prompt = f"آخر ردودج (لا تكررينها): {last_replies[-5:]}\n\nرسالة العضو: {message_text}"

    for attempt in range(3):
        try:
            response = await asyncio.wait_for(
                ai.aio.models.generate_content(
                    model=MODEL,
                    contents=prompt,
                    config={"system_instruction": SYSTEM},
                ),
                timeout=30,
            )
            answer = (response.text or "").strip()
            if not answer:
                raise RuntimeError("Gemini رجع رد فارغ")
            last_replies.append(answer)
            del last_replies[:-5]
            return answer
        except Exception as e:
            print(f"GEMINI ERROR (محاولة {attempt + 1}): {type(e).__name__}: {e}")
            if attempt == 2:
                raise
            await asyncio.sleep(2 * (attempt + 1))


async def is_for_sultana(message):
    if bot.user in message.mentions:
        return True
    if re.search(r"(?<!\w)(يا\s*)?سلطان[ةه](?!\w)", message.content):
        return True
    if message.guild and any(
        role in message.guild.me.roles for role in message.role_mentions
    ):
        return True
    ref = message.reference
    if ref and ref.message_id:
        original = ref.resolved
        if original is None:
            try:
                original = await message.channel.fetch_message(ref.message_id)
            except discord.HTTPException:
                return False
        author = getattr(original, "author", None)
        return author is not None and author.id == bot.user.id
    return False


@bot.event
async def on_ready():
    print(f"سلطانة اشتغلت: {bot.user} | {MODEL}")


@bot.event
async def on_message(message):
    if message.author.bot or not await is_for_sultana(message):
        return

    content = re.sub(rf"<@!?{bot.user.id}>", "", message.content).strip()

    async with message.channel.typing():
        try:
            answer = await ask_sultana(content or "العضو عمل منشن بدون كلام")
        except Exception:
            answer = "حصلت مشكلة عندي، جرب تكلمني تاني بعد شوية."

    await message.reply(answer[:1900])


bot.run(TOKEN)
