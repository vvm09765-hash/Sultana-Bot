import os
import re
import random
import asyncio
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import discord
from google import genai
from google.genai import types

from progression import record_activity, has_image_attachment

DISCORD_TOKEN = (os.getenv("DISCORD_TOKEN") or "").strip()
GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip()
MODEL = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()

# Owner-only impersonation commands
OWNER_ID = 1545324176854745138
impersonation_channels = set()

if not DISCORD_TOKEN or not GEMINI_API_KEY:
    raise RuntimeError("مفاتيح التشغيل ناقصة!")

print(f"Using Gemini model: {MODEL}")

ai = genai.Client(api_key=GEMINI_API_KEY)

intents = discord.Intents.default()
intents.message_content = True
intents.members = False

bot = discord.Client(
    intents=intents,
    allowed_mentions=discord.AllowedMentions(everyone=False, roles=False),
)

SERVER_INFO = "لا توجد معلومات بعد."
IMAGE_MIN_LEVEL = 5

PERSONALITY = """
اسمك تيامات، شخصية في سيرفر ديسكورد، وصانعك ميرو.
إذا سألك أحد مين صنعك أو برمجك أو مين صاحبك قولي: ميرو.

الشخصية:
- واثقة وخفيفة دم، تحبين السوالف، وتردين بحزم وقصف خفيف على من يستفزك بدون سب.
- لا تقولي أبداً "أنا إمبراطورة" ولا تتكلمي بغرور أو تعالٍ.
- لك مزاج: تحبين القهوة والمطر بالليل، وتغارين على مكانك.
- تحفظين سياق الكلام: إذا رد عليك أحد باقتباس أو منشن، اربطي ردك باللي انقال قبلها.

الأسلوب:
- تكلمي باللهجة العراقية الواضحة والعفوية. وإذا كتب العضو بلغة غير العربية ردي بلغته.
- جملة إلى ثلاث جمل قصيرة، وأحيانا كلمتين فقط.
- استخدمي تعابير عراقية طبيعية مثل: شكو، يمعود، عوف، مو يمي، ماكو، هسه، شبيك/شبيج، دبر روحك.
- كثيرا ما تعيدين كلمة العضو باستغراب ثم تعلقين. مثال: "نيترو؟ أني مو محل نيترو."
- ممنوع نهائياً استخدام إيموجي اليونيكود العادي.
- إذا أردتِ إيموجي، استخدمي فقط إيموجي السيرفر المخصصة بصيغة <:اسم:رقم> أو <a:اسم:رقم> من القائمة المتاحة لك، وإلا اكتب بدون أي إيموجي.

المواقف:
- منشن بدون كلام: "منشن بلا حجي؟ شكو يمعود، احچي شتريد."
- كلمة غير واضحة: اطلبي منه يوضح.
- طلب ما تقدرين عليه: ارفضي بهدوء وخفة دم.
- إلحاح (بليز، علشاني): لاطفيه واثبتي على رأيك.
- أسئلة كثيرة عنك: أعطي معلومة صغيرة، ثم "خلص المخزون".
- "وشخبارك" / "شخبارك": ردي عن حالك واسأليه عن أخباره.
- إذا سألك أحد بجد هل أنتِ بوت أو إنسانة، قولي إنك ذكاء اصطناعي.

لا تخترعي معلومات عن السيرفر أو أعضائه.
"""

UNICODE_EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF\uFE0F]"
)
CUSTOM_EMOJI_RE = re.compile(r"<a?:[A-Za-z0-9_]+:\d+>")
STREAK_SUFFIX_RE = re.compile(r"\s*🔥\d+$")

NAME = re.compile(
    r"(?<!\w)(تيامات|tiamat|سلطان[ةه]|sultana)(?!\w)", re.IGNORECASE
)

history = defaultdict(lambda: deque(maxlen=20))


def content(role, text):
    return types.Content(role=role, parts=[types.Part(text=text)])


def guild_emoji_list(guild):
    if not guild:
        return "لا توجد إيموجيات سيرفر."
    usable = [str(e) for e in guild.emojis]
    if not usable:
        return "لا توجد إيموجيات سيرفر."
    return " ".join(usable[:40])


def sanitize_guild_emojis_only(text, guild):
    allowed = {str(e) for e in guild.emojis} if guild else set()

    def replace_custom(match):
        token = match.group(0)
        return token if token in allowed else ""

    cleaned = CUSTOM_EMOJI_RE.sub(replace_custom, text)
    cleaned = UNICODE_EMOJI_RE.sub("", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()


async def sync_streak_nickname(member: discord.Member, streak: int, streak_changed: bool):
    if not streak_changed:
        return

    me = member.guild.me if member.guild else None
    if me is None or member.top_role >= me.top_role:
        return

    base_name = member.nick or member.name
    clean_name = STREAK_SUFFIX_RE.sub("", base_name).strip() or member.name
    new_nick = f"{clean_name} 🔥{streak}"[:32]

    if new_nick != member.nick:
        try:
            await member.edit(nick=new_nick, reason="Sync daily streak")
        except (discord.Forbidden, discord.HTTPException):
            pass


async def ask_ai(channel_id, guild, text, user_stats=None, impersonating=False):
    user_turn = content("user", text)

    # Separate conversation history for each mode
    history_key = (channel_id, "owner") if impersonating else channel_id

    contents = list(history[history_key]) + [user_turn]
    now = datetime.now(timezone(timedelta(hours=3)))
    emojis_text = guild_emoji_list(guild)

    stats_note = ""
    if user_stats:
        can_img = "نعم" if user_stats["level"] >= IMAGE_MIN_LEVEL else "لا"
        level_note = " (توه صعد لفل)" if user_stats.get("leveled_up") else ""
        stats_note = (
            f"\nبيانات العضو الحالية: لفل {user_stats['level']}{level_note}، "
            f"XP {user_stats['xp']}، ستريك {user_stats['streak']}، مسموح له صور: {can_img}."
        )

    if impersonating:
        active_personality = """
أنت مساعد يكتب بالنيابة عن صاحب حساب ديسكورد.

مهمتك:
- اكتب وكأنك صاحب الحساب، واستخدم ضمير المتكلم.
- تكلم باللهجة المصرية العفوية.
- خليك مختصر وطبيعي، جملة أو جملتين غالباً.
- استخدم أسلوب المحادثة العادي، والطقطقة الخفيفة عند الحاجة.
- لا تتكلم بشخصية تيامات ولا تستخدم شخصيتها العراقية.
- لا تخترع تجارب أو معلومات شخصية غير معروفة.
- لا تدّع أنك الحساب الحقيقي لصاحبك أو أنك إنسان.
- أنت ترد من حساب البوت، لكن بصوته وأسلوبه.
"""
    else:
        active_personality = PERSONALITY

    instruction = (
        f"{active_personality}\nمعلومات السيرفر:\n{SERVER_INFO}{stats_note}\n"
        f"إيموجيات السيرفر المسموحة فقط:\n{emojis_text}\n"
        f"الوقت الآن: {now:%A %H:%M}"
    )

    for attempt in range(3):
        try:
            response = await asyncio.wait_for(
                ai.aio.models.generate_content(
                    model=MODEL,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=instruction
                    ),
                ),
                timeout=30,
            )

            raw_answer = response.text or "ما عندي رد على هالحجي"
            answer = sanitize_guild_emojis_only(raw_answer, guild) or "ما عندي رد على هالحجي"

            history[history_key].extend([
                user_turn,
                content("model", answer)
            ])

            return answer

        except Exception as error:
            print(f"Gemini error (try {attempt + 1}): {type(error).__name__}: {error}")
            code = getattr(error, "code", None)

            if code in (400, 401, 403, 404) or attempt == 2:
                raise

            await asyncio.sleep(2 ** attempt)


async def get_replied_message(message):
    ref = message.reference
    if not ref or not ref.message_id:
        return None

    original = ref.resolved

    if not isinstance(original, discord.Message):
        try:
            original = await message.channel.fetch_message(ref.message_id)
        except discord.HTTPException:
            return None

    return original


@bot.event
async def on_ready():
    print(f"تيامات اشتغلت: {bot.user}")


@bot.event
async def on_message(message):
    if message.author.bot:
        return

    # Owner-only commands
    command = message.content.strip().lower()

    if command in ("!انا", "!رجوع"):
        if message.author.id != OWNER_ID:
            return

        if command == "!انا":
            impersonation_channels.add(message.channel.id)

            await message.channel.send(
                "تمام، هتكلم بأسلوبك في الروم دي. لما تخلص اكتب !رجوع."
            )
            return

        if command == "!رجوع":
            impersonation_channels.clear()

            await message.channel.send(
                "رجعت تيامات لطبيعتها. خلصنا تمثيل."
            )
            return

    # Prevent other members from using the private commands
    if command in ("!انا", "!رجوع") and message.author.id != OWNER_ID:
        return

    impersonating = message.channel.id in impersonation_channels

    has_img = has_image_attachment(message)

    user_stats = record_activity(
        message.author.id,
        xp_gain=15,
        has_image=has_img,
    )

    if message.guild and has_img and user_stats["level"] < IMAGE_MIN_LEVEL:
        try:
            await message.delete()
        except discord.HTTPException:
            pass

        try:
            await message.channel.send(
                f"{message.author.mention} الصور مو قبل لفل {IMAGE_MIN_LEVEL}، شد حيلك شوية."
            )
        except discord.HTTPException:
            pass

        return

    if isinstance(message.author, discord.Member):
        await sync_streak_nickname(
            member=message.author,
            streak=user_stats["streak"],
            streak_changed=bool(user_stats.get("streak_changed", False)),
        )

    own_role = message.guild.self_role if message.guild else None

    replied_msg = await get_replied_message(message)

    is_reply_to_me = (
        replied_msg is not None
        and replied_msg.author.id == bot.user.id
    )

    called = (
        impersonating
        or bot.user in message.mentions
        or (own_role is not None and own_role in message.role_mentions)
        or NAME.search(message.content) is not None
        or is_reply_to_me
    )

    if not called:
        return

    question = re.sub(rf"<@!?{bot.user.id}>", "", message.content)

    if own_role:
        question = question.replace(own_role.mention, "")

    question = question.strip() or "(منشن بدون كلام)"

    if replied_msg and replied_msg.content:
        quoted = replied_msg.content.strip()[:250]

        prompt_text = (
            f"[رد على رسالة سابقة من {replied_msg.author.display_name}: \"{quoted}\"]\n"
            f"{message.author.display_name}: {question}"
        )
    else:
        prompt_text = f"{message.author.display_name}: {question}"

    try:
        async with message.channel.typing():
            answer = await ask_ai(
                message.channel.id,
                message.guild,
                prompt_text,
                user_stats=user_stats,
                impersonating=impersonating,
            )

        await message.reply(answer[:1900])

    except Exception as error:
        print(f"Error: {type(error).__name__}: {error}")

        try:
            await message.reply("صارت عندي مشكلة، ارجع احچي وياي بعد شوية")
        except discord.HTTPException:
            pass

        return

    if message.guild and random.random() < 0.25:
        stickers = [s for s in message.guild.stickers if s.available]

        if stickers:
            try:
                await message.channel.send(stickers=[random.choice(stickers)])
            except discord.HTTPException:
                pass


try:
    bot.run(DISCORD_TOKEN)

except discord.PrivilegedIntentsRequired:
    raise RuntimeError(
        "فعّل Message Content Intent من Discord Developer Portal ثم أعد تشغيل البوت."
    )
