"""Анекдоты: берём из онлайн-базы, не повторяем (помним уже присланные)."""
import hashlib
import json
import random
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
STATE = HERE / "jokes_state.json"   # хеши уже присланных шуток
LOCAL = HERE / "my_jokes.txt"       # ваши любимые: шутки разделяйте пустой строкой

API = "http://rzhunemogu.ru/RandJSON.aspx?CType={}"
# Типы: 1 анекдот, 3 стишок, 4 афоризм, 5 цитата, 6 тост, 8 статус
TITLES = {1: "😄 Анекдот", 3: "📝 Стишок", 4: "💬 Афоризм", 5: "💬 Цитата", 8: "📱 Статус"}
# Разнообразие по дням недели (0 = понедельник). Остальные дни — анекдот.
WEEK_PLAN = {5: 4, 6: 3}  # суббота — афоризм, воскресенье — стишок

# Минимальная длина зависит от типа: афоризмы короткие, раньше их отсекал общий порог 60
MIN_LEN = {1: 60, 3: 40, 4: 15, 5: 15, 8: 15}
MAX_LEN = 700

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "*/*",
}

MAX_ATTEMPTS = 15   # попыток найти новую шутку
MAX_NET_FAILS = 3   # столько сетевых ошибок подряд — и сразу запасной список

FALLBACK = [
    "— Доктор, я скоро умру? — Не знаю, я же не налоговая.",
    "Купил абонемент в спортзал. Теперь у меня есть повод ходить мимо него с чувством вины.",
    "— Ты почему опоздал? — Ехал на автобусе. — И что? — Он ехал на другом.",
    "Студент — это организм, который превращает кофе в зачёты.",
    "Диета — это когда ешь то, что не хочешь, чтобы стать тем, кем не станешь.",
]


class FetchError(Exception):
    """Сетевая ошибка или сайт недоступен (в отличие от «шутка не подошла»)."""


def _hash(text: str) -> str:
    norm = re.sub(r"[^а-яa-z0-9]", "", text.lower())
    return hashlib.md5(norm.encode()).hexdigest()[:10]


def _load() -> list:
    try:
        return [h[:10] for h in json.loads(STATE.read_text(encoding="utf-8"))]
    except Exception:
        return []


def _save(seen: list) -> None:
    try:
        STATE.write_text(json.dumps(seen[-1000:]), encoding="utf-8")
    except Exception as e:
        print(f"[jokes] cannot save state: {e!r}")


def _fetch(ctype: int):
    """Вернуть текст шутки, None если шутка не подошла, FetchError если сайт недоступен."""
    try:
        r = requests.get(API.format(ctype), headers=HEADERS, timeout=8)
        r.raise_for_status()
    except Exception as e:
        print(f"[jokes] request failed: {e!r}")
        raise FetchError(str(e))

    r.encoding = "windows-1251"
    m = re.search(r'"content"\s*:\s*"(.*)"\s*}', r.text, re.S)
    if not m:
        print(f"[jokes] no content match, status={r.status_code}, body={r.text[:200]!r}")
        return None

    text = m.group(1).replace("\r", "").strip()
    if not (MIN_LEN.get(ctype, 30) <= len(text) <= MAX_LEN):
        return None  # слишком короткие/длинные не берём
    if re.search(r"https?://|www\.", text):
        return None  # с рекламой не берём
    return text


def _local_pool() -> list:
    pool = list(FALLBACK)
    if LOCAL.exists():
        try:
            pool += [
                p.strip()
                for p in LOCAL.read_text(encoding="utf-8-sig").split("\n\n")
                if p.strip()
            ]
        except Exception as e:
            print(f"[jokes] cannot read my_jokes.txt: {e!r}")
    return pool


def get_joke(force_anecdote: bool = False) -> str:
    seen = _load()
    day = datetime.now(timezone(timedelta(hours=5))).weekday()
    ctype = 1 if force_anecdote else WEEK_PLAN.get(day, 1)

    net_fails = 0
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            text = _fetch(ctype)
        except FetchError:
            net_fails += 1
            if net_fails >= MAX_NET_FAILS:
                print("[jokes] site unreachable, using fallback")
                break
            continue

        if text and _hash(text) not in seen:
            seen.append(_hash(text))
            _save(seen)
            print(f"[jokes] ok from site, attempt {attempt}")
            return f"{TITLES.get(ctype, '😄')}\n\n{text}"

    print("[jokes] FALLBACK used")
    pool = [t for t in _local_pool() if _hash(t) not in seen] or _local_pool()
    text = random.choice(pool)
    seen.append(_hash(text))
    _save(seen)
    return f"😄 Анекдот\n\n{text}"


if __name__ == "__main__":
    print(get_joke())
