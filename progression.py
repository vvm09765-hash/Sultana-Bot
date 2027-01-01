import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA_FILE = Path("users_data.json")
TZ = timezone(timedelta(hours=3))


def load_data():
    if not DATA_FILE.exists():
        return {}
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_data(data):
    DATA_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def xp_for_level(level: int) -> int:
    return level * 100


def record_activity(
    user_id: int | str,
    xp_gain: int = 15,
    has_image: bool = False,
):
    data = load_data()
    key = str(user_id)
    now = datetime.now(TZ)
    today = now.strftime("%Y-%m-%d")
    yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%d")

    user = data.get(key, {"xp": 0, "level": 1, "streak": 0, "last_day": None})
    old_streak = user["streak"]
    streak_changed = False

    if user["last_day"] != today:
        if user["last_day"] == yesterday:
            user["streak"] += 1
        else:
            user["streak"] = 1
        user["last_day"] = today
        streak_changed = user["streak"] != old_streak or old_streak == 0

    gain = xp_gain + (5 if has_image else 0)
    user["xp"] += gain
    leveled_up = False
    while user["xp"] >= xp_for_level(user["level"]):
        user["xp"] -= xp_for_level(user["level"])
        user["level"] += 1
        leveled_up = True

    data[key] = user
    save_data(data)

    result = dict(user)
    result["streak_changed"] = streak_changed
    result["leveled_up"] = leveled_up
    return result


def has_image_attachment(message) -> bool:
    for att in message.attachments:
        if att.content_type and att.content_type.startswith("image/"):
            return True
    return False
