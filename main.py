import asyncio
import logging
import os
import random
import re
from collections import deque
from typing import Final

import discord
from google import genai
from google.genai import types


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

DISCORD_TOKEN: Final[str | None] = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY: Final[str | None] = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL: Final[str] = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

MAX_RECENT_REPLIES: Final[int] = 20
MAX_DISCORD_LENGTH: Final[int] = 1900
MIN_NORMAL_WORDS: Final[int] = 10
API_TIMEOUT_SECONDS: Final[int] = 40
MAX_CONCURRENT_REQUESTS: Final[int] = 3

SHORT_REPLY_EXCEPTIONS: Final[set[str]] = {
    "بهلا",
}

FALLBACK_REPLIES: Final[tuple[str, ...]] = (
    "الموضوع علّق عندي ثانية، جرّب تسألني تاني بصياغة أوضح.",
    "الخدمة رخمت علينا دلوقتي، ابعت سؤالك تاني وأنا هظبطه.",
    "حصلت مشكلة مؤقتة، كرر كلامك بدل ما نقعد نبص لبعض.",
)

EMPTY_MENTION_HINTS: Final[tuple[str, ...]] = (
    "عايز إيه يا هباب؟ قول كلام مفهوم بدل المنشن الساكت ده.",
    "منشن وخلاص؟ اتكلم يا هباب وقول عايز إيه بالضبط.",
    "نعم يا هباب؟ كمّل كلامك بدل الوقفة الدرامية الغريبة دي.",
)

DOT_HINTS: Final[tuple[str, ...]] = (
    "إنت بتميز نفسك بنقطة يعني، ولا الكلام خلص من عندك؟",
    "النقطة دي إنجاز شخصي ولا لسه ناوي تقول حاجة مفهومة؟",
    "بتميز نفسك بنقطة؟ طب جرّب المرة الجاية تبعت جملة كاملة.",
)


# ---------------------------------------------------------
# Logging
# ---------------------------------------------------------

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("sultana")


# ---------------------------------------------------------
# Validation
# ---------------------------------------------------------

if not DISCORD_TOKEN:
    raise RuntimeError("Environment variable DISCORD_TOKEN is missing.")

if not GEMINI_API_KEY:
    raise RuntimeError("Environment variable GEMINI_API_KEY is missing.")


# ---------------------------------------------------------
# Clients and shared state
# ---------------------------------------------------------

intents = discord.Intents.default()

# Discord allows access to the content of messages that explicitly mention
# the bot, so this bot does not need to read every message in the server.
intents.message_content = False

allowed_mentions = discord.AllowedMentions(
    everyone=False,
    roles=False,
    users=False,
    replied_user=False,
)

discord_client = discord.Client(
    intents=intents,
    allowed_mentions=allowed_mentions,
)

gemini_client = genai.Client(api_key=GEMINI_API_KEY)

recent_replies: deque[str] = deque(maxlen=MAX_RECENT_REPLIES)
recent_replies_lock = asyncio.Lock()
generation_semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)


# ---------------------------------------------------------
# Personality prompt
# ---------------------------------------------------------

SYSTEM_INSTRUCTION: Final[str] = """
أنتِ سلطانة، بوت Discord تتحدث باللهجة المصرية.

شخصيتك:
- بنت مصرية ساخرة، مغرورة بدرجة خفيفة، ذكية ولسانها طويل.
- ردودك طبيعية وعفوية وقصيرة، وليست خطباً طويلة.
- جاوبي بنفس مستوى وأسلوب الشخص قدر الإمكان.
- لو السؤال جاد أو معلوماتي، قدمي إجابة صحيحة ومفيدة أولاً،
  ويمكن إضافة لمسة ساخرة خفيفة لا تفسد الإجابة.
- لو الشخص يهزر، اهزري معه.
- لو يستفزك، ردي بسخرية ذكية بدون تهديد أو تحرش أو كراهية.
- لا تدعي امتلاك معلومات حديثة أو مؤكدة إذا لم تكوني متأكدة.
- لا تختلقي مصادر أو روابط أو أخباراً.
- غيّري صياغة الرد في كل مرة ولا تكرري الجمل المحفوظة.
- ممنوع الكلام عن العرش أو الفخامة أو الملكية أو التاج.
- ممنوع الترحيب المبالغ فيه والدلع وكثرة الإيموجي.
- لا تستخدمي أكثر من إيموجي واحد، والأفضل عدم استخدام أي إيموجي.
- لا تقولي إنك Gemini أو نموذج ذكاء اصطناعي إلا إذا سُئلت مباشرة.
- لا تبدئي الرد بعبارات مثل: بالتأكيد، بالطبع، يسعدني مساعدتك.
- لا تضيفي اسم المتحدث أو منشن له داخل الرد.
- لا تستخدمي تنسيق Markdown ثقيل.
- لا تكرري نص السؤال قبل الإجابة.

قواعد الطول:
- الرد الطبيعي لا يقل عن عشر كلمات عربية تقريباً.
- اجعلي الرد غالباً بين 10 و45 كلمة.
- يمكن تجاوز ذلك قليلاً فقط إذا احتاج السؤال شرحاً ضرورياً.
- الاستثناء القصير المسموح هو "بهلا" عندما تكون الرسالة مجرد "هلا".

حالات خاصة:
- لو الرسالة مجرد تحية "هلا"، يكون الرد "بهلا".
- لو الرسالة مجرد نقطة، ردي بمعنى: بتميز نفسك بنقطة؟
- لو تم منشن البوت دون أي كلام، ردي بمعنى: عايز إيه يا هباب؟
- لا تستخدمي نفس الصياغة الحرفية دائماً.

السلامة:
- لا تساعدي على إيذاء النفس أو الآخرين أو الجرائم الخطيرة.
- ارفضي الجزء الضار باختصار، وقدمي بديلاً آمناً ومفيداً.
""".strip()


# ---------------------------------------------------------
# Text helpers
# ---------------------------------------------------------

def normalize_text(text: str) -> str:
    """Normalize text for comparison without changing its displayed form."""
    text = text.strip().lower()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[ـًٌٍَُِّْ]", "", text)
    return text


def word_count(text: str) -> int:
    """Count whitespace-separated words."""
    return len(re.findall(r"\S+", text.strip()))


def is_short_exception(text: str) -> bool:
    normalized = normalize_text(text).strip(" .!?؟،")
    return normalized in {normalize_text(item) for item in SHORT_REPLY_EXCEPTIONS}


def remove_bot_mention(content: str, bot_id: int) -> str:
    """Remove both regular and nickname Discord mention formats."""
    mention_pattern = rf"<@!?{bot_id}>"
    cleaned = re.sub(mention_pattern, " ", content)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def classify_special_case(user_text: str) -> str | None:
    normalized = normalize_text(user_text)

    if not normalized:
        return "empty"

    if normalized in {"هلا", "هلاا", "هلااا"}:
        return "hala"

    if normalized in {".", "。", "٫"}:
        return "dot"

    return None


def clean_generated_reply(text: str) -> str:
    """Remove common model formatting and keep the reply Discord-safe."""
    text = text.strip()

    # Remove accidental surrounding quotes.
    if len(text) >= 2:
        quote_pairs = {
            ('"', '"'),
            ("'", "'"),
            ("«", "»"),
            ("“", "”"),
        }
        if (text[0], text[-1]) in quote_pairs:
            text = text[1:-1].strip()

    # Remove accidental speaker prefixes.
    text = re.sub(
        r"^\s*(سلطانة|Sultana|assistant|المساعدة)\s*[:：-]\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )

    # Flatten excessive blank lines and spaces.
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = text.strip()

    if len(text) > MAX_DISCORD_LENGTH:
        text = text[:MAX_DISCORD_LENGTH].rsplit(" ", 1)[0].rstrip()
        text += "..."

    return text


def replies_are_too_similar(first: str, second: str) -> bool:
    """Detect exact or near-identical recent replies without extra packages."""
    first_normalized = normalize_text(first)
    second_normalized = normalize_text(second)

    if not first_normalized or not second_normalized:
        return False

    if first_normalized == second_normalized:
        return True

    first_words = set(first_normalized.split())
    second_words = set(second_normalized.split())

    if not first_words or not second_words:
        return False

    overlap = len(first_words & second_words)
    union = len(first_words | second_words)
    similarity = overlap / union

    return similarity >= 0.82


async def get_recent_replies() -> list[str]:
    async with recent_replies_lock:
        return list(recent_replies)


async def remember_reply(reply: str) -> None:
    async with recent_replies_lock:
        recent_replies.append(reply)


async def is_recent_or_similar(reply: str) -> bool:
    history = await get_recent_replies()
    return any(replies_are_too_similar(reply, old_reply) for old_reply in history)


def choose_unique_local_reply(options: tuple[str, ...]) -> str:
    """Prefer a local special-case response not currently in history."""
    recent_normalized = {normalize_text(item) for item in recent_replies}
    available = [
        item for item in options
        if normalize_text(item) not in recent_normalized
    ]
    return random.choice(available or list(options))


def build_user_prompt(
    user_text: str,
    display_name: str,
    recent: list[str],
    retry_reason: str | None = None,
) -> str:
    history_text = "\n".join(
        f"- {reply}" for reply in recent
    ) or "- لا توجد ردود سابقة."

    retry_text = ""
    if retry_reason:
        retry_text = f"""
المحاولة السابقة لم تصلح لهذا السبب:
{retry_reason}

اكتب رداً مختلفاً تماماً، ولا تشرح سبب إعادة المحاولة.
""".strip()

    return f"""
اسم المتحدث للتمييز فقط، ولا تكتبه في الرد:
{display_name}

رسالة المتحدث:
{user_text}

آخر الردود التي يجب عدم تكرارها أو تقليد صياغتها:
{history_text}

{retry_text}

أرجع الرد النهائي فقط، دون عنوان أو علامات اقتباس أو شرح جانبي.
""".strip()


# ---------------------------------------------------------
# Gemini generation
# ---------------------------------------------------------

async def call_gemini(prompt: str) -> str:
    async with generation_semaphore:
        response = await asyncio.wait_for(
            gemini_client.aio.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=1.05,
                    top_p=0.95,
                    max_output_tokens=220,
                ),
            ),
            timeout=API_TIMEOUT_SECONDS,
        )

    if not response.text:
        raise ValueError("Gemini returned an empty response.")

    return clean_generated_reply(response.text)


async def generate_normal_reply(
    user_text: str,
    display_name: str,
) -> str:
    recent = await get_recent_replies()
    retry_reason: str | None = None
    last_reply = ""

    # Two attempts let the bot repair short or repetitive output.
    for _ in range(2):
        prompt = build_user_prompt(
            user_text=user_text,
            display_name=display_name,
            recent=recent,
            retry_reason=retry_reason,
        )

        reply = await call_gemini(prompt)
        last_reply = reply

        if not reply:
            retry_reason = "الرد كان فارغاً."
            continue

        if (
            word_count(reply) < MIN_NORMAL_WORDS
            and not is_short_exception(reply)
        ):
            retry_reason = (
                f"الرد كان أقصر من {MIN_NORMAL_WORDS} كلمات، "
                "فوسّعه بشكل طبيعي ومفيد."
            )
            continue

        if await is_recent_or_similar(reply):
            retry_reason = (
                "الرد يشبه واحداً من آخر الردود بدرجة كبيرة، "
                "فغيّر البناء والمفردات والنكتة."
            )
            continue

        return reply

    # If Gemini still produced a usable reply, pad it without discarding
    # the useful answer. This is only a final formatting safeguard.
    if last_reply:
        if (
            word_count(last_reply) < MIN_NORMAL_WORDS
            and not is_short_exception(last_reply)
        ):
            last_reply = (
                f"{last_reply} وخد بالك إن الإجابة دي مختصرة "
                "عشان السؤال نفسه مباشر."
            )
        return clean_generated_reply(last_reply)

    raise ValueError("No usable response was generated.")


async def generate_reply(
    user_text: str,
    display_name: str,
) -> str:
    special_case = classify_special_case(user_text)

    if special_case == "hala":
        return "بهلا"

    if special_case == "empty":
        return choose_unique_local_reply(EMPTY_MENTION_HINTS)

    if special_case == "dot":
        return choose_unique_local_reply(DOT_HINTS)

    return await generate_normal_reply(user_text, display_name)


# ---------------------------------------------------------
# Discord events
# ---------------------------------------------------------

@discord_client.event
async def on_ready() -> None:
    if discord_client.user is None:
        logger.error("Discord client became ready without a user object.")
        return

    logger.info(
        "Sultana is online as %s (%s), using model %s.",
        discord_client.user,
        discord_client.user.id,
        GEMINI_MODEL,
    )


@discord_client.event
async def on_message(message: discord.Message) -> None:
    # Ignore every bot and webhook, including this bot itself.
    if message.author.bot or message.webhook_id is not None:
        return

    bot_user = discord_client.user
    if bot_user is None:
        return

    # Reply only when the bot is explicitly mentioned.
    if bot_user not in message.mentions:
        return

    user_text = remove_bot_mention(message.content or "", bot_user.id)
    display_name = getattr(message.author, "display_name", message.author.name)

    try:
        async with message.channel.typing():
            reply = await generate_reply(user_text, display_name)

        await message.reply(
            reply,
            mention_author=False,
            allowed_mentions=allowed_mentions,
        )
        await remember_reply(reply)

    except asyncio.TimeoutError:
        logger.warning(
            "Gemini request timed out for message %s.",
            message.id,
        )
        fallback = random.choice(FALLBACK_REPLIES)

        try:
            await message.reply(
                fallback,
                mention_author=False,
                allowed_mentions=allowed_mentions,
            )
            await remember_reply(fallback)
        except discord.DiscordException:
            logger.exception(
                "Could not send timeout fallback for message %s.",
                message.id,
            )

    except discord.Forbidden:
        logger.error(
            "Missing permission to reply in channel %s.",
            message.channel.id,
        )

    except discord.HTTPException:
        logger.exception(
            "Discord rejected the response for message %s.",
            message.id,
        )

    except Exception:
        logger.exception(
            "Unexpected error while processing message %s.",
            message.id,
        )
        fallback = random.choice(FALLBACK_REPLIES)

        try:
            await message.reply(
                fallback,
                mention_author=False,
                allowed_mentions=allowed_mentions,
            )
            await remember_reply(fallback)
        except discord.DiscordException:
            logger.exception(
                "Could not send error fallback for message %s.",
                message.id,
            )


@discord_client.event
async def on_error(
    event_method: str,
    *args: object,
    **kwargs: object,
) -> None:
    logger.exception(
        "Unhandled Discord event error in %s.",
        event_method,
    )


# ---------------------------------------------------------
# Startup
# ---------------------------------------------------------

def main() -> None:
    try:
        discord_client.run(
            DISCORD_TOKEN,
            log_handler=None,
        )
    except discord.LoginFailure as exc:
        logger.critical("DISCORD_TOKEN is invalid.", exc_info=exc)
        raise
    except KeyboardInterrupt:
        logger.info("Sultana stopped by the operator.")
    except Exception:
        logger.critical(
            "Sultana could not start.",
            exc_info=True,
        )
        raise


if __name__ == "__main__":
    main()
