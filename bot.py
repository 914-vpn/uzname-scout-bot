# bot.py — Telegram-бот поиска свободных 5–6-буквенных юзернеймов
# Работает на Render (Web Service) + UptimeRobot + Telethon StringSession
# Все ключи берутся из переменных окружения Render:
#   BOT_TOKEN, API_ID, API_HASH, TELETHON_SESSION

import asyncio
import os
import random
import re
from datetime import date

from dotenv import load_dotenv
from aiohttp import web

from aiogram import Bot, Dispatcher, Router, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message, CallbackQuery,
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
)

from telethon import TelegramClient, errors
from telethon.sessions import StringSession
from telethon.tl.functions.contacts import ResolveUsernameRequest


# ─────────────────────────── КОНФИГ ───────────────────────────
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
API_ID = int(os.getenv("API_ID", "0") or "0")
API_HASH = os.getenv("API_HASH", "")
TELETHON_SESSION = os.getenv("TELETHON_SESSION", "")

_missing = [
    name for name, val in (
        ("BOT_TOKEN", BOT_TOKEN),
        ("API_ID", API_ID),
        ("API_HASH", API_HASH),
        ("TELETHON_SESSION", TELETHON_SESSION),
    ) if not val
]
if _missing:
    raise SystemExit(f"Не хватает переменных окружения: {', '.join(_missing)}")


# ─────────────────────────── ОЦЕНКА ───────────────────────────
RE_VALID = re.compile(r"^[A-Za-z]{5,6}$")

HOT_ROOTS = {
    "crypto", "shop", "bank", "news", "auto", "king", "star",
    "gold", "cash", "love", "game", "play", "tech", "life",
    "work", "home", "club", "team", "farm", "loan", "coin",
    "moon", "rock", "fire", "cool", "best", "fast", "top",
    "pro", "vip", "plus", "free", "open", "real",
}

VOWELS = set("aeiouAEIOU")


def _is_pronounceable(u: str) -> bool:
    run = 0
    for c in u:
        if c in VOWELS:
            run = 0
        else:
            run += 1
            if run >= 3:
                return False
    return True


def _score(u: str) -> int:
    if not RE_VALID.match(u):
        return 0

    s = 60 if len(u) == 5 else 45

    if _is_pronounceable(u):
        s += 20

    v = sum(1 for c in u if c in VOWELS)
    if 1 <= v <= 2:
        s += 10
    elif v >= 3:
        s -= 10

    if any(u[i] == u[i + 1] for i in range(len(u) - 1)):
        s -= 25

    if u[0] in "xq" or u[-1] in "xzq":
        s -= 15

    low = u.lower()
    for root in HOT_ROOTS:
        if low.startswith(root) or low.endswith(root) or low == root:
            s += 25
            break

    return max(0, min(100, s))


def estimate(username: str) -> tuple[int, int]:
    u = username.lstrip("@")
    sc = _score(u)
    if sc == 0:
        return (0, 0)
    if sc >= 90:
        return (300, 900)
    if sc >= 80:
        return (120, 400)
    if sc >= 70:
        return (50, 180)
    if sc >= 60:
        return (20, 80)
    if sc >= 45:
        return (8, 30)
    return (3, 12)


def explain(a: str, b: str) -> str:
    a, b = a.lstrip("@"), b.lstrip("@")
    lines = []

    if len(a) != len(b):
        w = a if len(a) < len(b) else b
        lines.append(f"• длина: <code>{w}</code> короче")

    pa, pb = _is_pronounceable(a), _is_pronounceable(b)
    if pa != pb:
        w = a if pa else b
        lines.append(f"• произносимость: <code>{w}</code> читается легче")

    rep_a = any(a[i] == a[i + 1] for i in range(len(a) - 1))
    rep_b = any(b[i] == b[i + 1] for i in range(len(b) - 1))
    if rep_a != rep_b:
        w = a if not rep_a else b
        lines.append(f"• у <code>{w}</code> нет повторов подряд")

    def _hot(x: str) -> bool:
        low = x.lower()
        return any(low.startswith(r) or low.endswith(r) or low == r for r in HOT_ROOTS)

    ha, hb = _hot(a), _hot(b)
    if ha != hb:
        w = a if ha else b
        lines.append(f"• <code>{w}</code> содержит популярный корень")

    return "\n".join(lines) if lines else "• по эвристикам имена сопоставимы"


# ─────────────────────────── ГЕНЕРАТОР ────────────────────────
VOWELS_STR = "aeiou"
CONSONANTS_STR = "bcdfghjklmnpqrstvwxyz"


def _clean(s: str) -> str:
    return "".join(c for c in s if c.isalpha())


def expand_template(tpl: str, limit: int = 40) -> list[str]:
    tpl = tpl.strip().lstrip("@").lower()
    if "?" not in tpl:
        return []

    # если шаблон короче 5 — добиваем ?, чтобы попасть в 5–6 букв
    if len(tpl) < 5:
        tpl += "?" * (5 - len(tpl))

    positions = [i for i, c in enumerate(tpl) if c == "?"]
    if len(positions) > 2:
        return []

    alphabet = list("abcdefghijklmnopqrstuvwxyz")
    out: list[str] = []

    if len(positions) == 1:
        p = positions[0]
        for c in alphabet:
            v = tpl[:p] + c + tpl[p + 1:]
            if RE_VALID.match(v):
                out.append(v)
    else:
        p1, p2 = positions
        combos = [(c1, c2) for c1 in alphabet for c2 in alphabet]
        random.shuffle(combos)
        for c1, c2 in combos:
            arr = list(tpl)
            arr[p1] = c1
            arr[p2] = c2
            v = "".join(arr)
            if RE_VALID.match(v):
                out.append(v)
                if len(out) >= limit:
                    break

    return out[:limit]


def from_word_variants(word: str, limit: int = 40) -> list[str]:
    word = _clean(word).lower()
    if not word:
        return []

    out = set()
    n = len(word)

    if 5 <= n <= 6:
        out.add(word)
    elif n > 6:
        for start in range(0, n - 4):
            for length in (5, 6):
                sub = word[start:start + length]
                if RE_VALID.match(sub):
                    out.add(sub)
    elif n < 5:
        need = 5 - n
        pool = ["x", "s", "e", "a", "o", "r", "n", "t", "l", "k", "p"]
        for suf in pool:
            v = word + suf * need
            if RE_VALID.match(v):
                out.add(v)
        for pre in pool:
            v = pre * need + word
            if RE_VALID.match(v):
                out.add(v)
    elif n == 5:
        for c in "esrtnlao":
            v = word + c
            if RE_VALID.match(v):
                out.add(v)
            v = c + word
            if RE_VALID.match(v):
                out.add(v)

    return sorted(out)[:limit]


def random_word(length: int) -> str:
    w = []
    for _ in range(length):
        prev = w[-1] if w else None
        if prev is None:
            pool = CONSONANTS_STR
        elif prev in VOWELS_STR:
            pool = CONSONANTS_STR
        else:
            pool = VOWELS_STR
        w.append(random.choice(pool))
    return "".join(w)


def random_batch(count: int = 80) -> list[str]:
    out = set()
    tries = 0
    while len(out) < count and tries < count * 5:
        tries += 1
        length = random.choice([5, 6])
        w = random_word(length)
        if RE_VALID.match(w) and not any(w[i] == w[i + 1] for i in range(len(w) - 1)):
            out.add(w)
    return list(out)


# ─────────────────────────── CHECKER ──────────────────────────
class Checker:
    def __init__(self):
        self.client = TelegramClient(
            StringSession(TELETHON_SESSION),
            API_ID,
            API_HASH,
        )
        self._lock = asyncio.Lock()

    async def start(self):
        await self.client.connect()
        if not await self.client.is_user_authorized():
            raise SystemExit("TELETHON_SESSION недействительна или не авторизована")

    async def stop(self):
        await self.client.disconnect()

    async def check(self, username: str) -> tuple[str, int | None]:
        """Возвращает (status, wait_seconds).
        status: 'free' | 'taken' | 'fragment' | 'invalid' | 'flood' | 'error'
        """
        u = username.lstrip("@")
        async with self._lock:
            try:
                await self.client(ResolveUsernameRequest(u))
                return ("taken", None)
            except errors.UsernameNotOccupiedError:
                return ("free", None)
            except errors.UsernameInvalidError:
                return ("invalid", None)
            except errors.FloodWaitError as e:
                return ("flood", e.seconds)
            except Exception as e:
                # Некоторые версии Telethon отдают ошибку покупки имени на Fragment
                if "purchase" in str(e).lower() or "fragment" in str(e).lower():
                    return ("fragment", None)
                return ("error", None)


# ─────────────────────────── STORAGE ──────────────────────────
_top_today: dict[str, list[tuple[str, int, int]]] = {}


def add_top(name: str, lo: int, hi: int):
    key = date.today().isoformat()
    arr = _top_today.setdefault(key, [])
    arr.append((name, lo, hi))
    arr.sort(key=lambda x: x[2], reverse=True)
    # убираем дубликаты, оставляя максимальную оценку
    seen = set()
    uniq = []
    for item in arr:
        if item[0] not in seen:
            seen.add(item[0])
            uniq.append(item)
    _top_today[key] = uniq[:20]


def get_top_today() -> list[tuple[str, int, int]]:
    return _top_today.get(date.today().isoformat(), [])


# ─────────────────────────── КЛАВИАТУРЫ ───────────────────────
def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔍 Искать юз")],
            [KeyboardButton(text="🥊 Битва юзов")],
            [KeyboardButton(text="🎲 Рандом")],
            [KeyboardButton(text="✅ Проверить @")],
            [KeyboardButton(text="📊 Топ дня"), KeyboardButton(text="❓ Помощь")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Выбери действие…",
    )


def cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Отмена", callback_data="cancel")]
    ])


# ─────────────────────────── ХЕНДЛЕРЫ ─────────────────────────
router = Router()


class S(StatesGroup):
    search = State()
    battle = State()
    check = State()


HELP_TEXT = (
    "📖 <b>Как пользоваться</b>\n\n"
    "🔍 <b>Искать юз</b> — введи слово (<code>shop</code>) или шаблон (<code>ab?d</code>).\n"
    "Бот соберёт варианты 5–6 букв (только A–Z), проверит в Telegram и покажет свободные с оценкой.\n\n"
    "🥊 <b>Битва юзов</b> — два имени через пробел: <code>@bravo @lumen</code>\n\n"
    "🎲 <b>Рандом</b> — случайные произносимые 5–6-буквенные имена, сразу со статусом и ценой.\n\n"
    "✅ <b>Проверить @</b> — быстрая проверка одного имени.\n\n"
    "📊 <b>Топ дня</b> — самые дорогие свободные, найденные сегодня.\n\n"
    "⚠️ <b>Важно</b>\n"
    "• Оценка — эвристика, не гарантия цены.\n"
    "• 4 буквы в профиль поставить нельзя (только NFT).\n"
    "• Чтобы выставить на Fragment: включи 2FA заранее, займи имя, выдержи срок, пройди KYC, оплати 5 GRAM.\n"
    "• Тапни по имени в ответе — оно скопируется в буфер."
)


@router.message(CommandStart())
async def cmd_start(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(
        "Привет! Я ищу <b>свободные 5–6-буквенные имена</b> в Telegram и оцениваю их.\n\n"
        "Выбери действие на клавиатуре 👇",
        reply_markup=main_menu(),
    )


@router.message(Command("help"))
@router.message(F.text == "❓ Помощь")
async def cmd_help(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(HELP_TEXT, reply_markup=main_menu())


@router.callback_query(F.data == "cancel")
async def on_cancel(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text("Отменено.")
    await cb.answer()


# ─── Вход в состояния (регистрируем ДО state-хендлеров!) ───
@router.message(F.text == "🔍 Искать юз")
@router.message(Command("find"))
async def on_search(m: Message, state: FSMContext):
    await state.set_state(S.search)
    await m.answer(
        "Введи слово или шаблон (<code>shop</code>, <code>ab?d</code>):",
        reply_markup=cancel_kb(),
    )


@router.message(F.text == "🥊 Битва юзов")
@router.message(Command("battle"))
async def on_battle(m: Message, state: FSMContext):
    await state.set_state(S.battle)
    await m.answer(
        "Отправь два имени через пробел: <code>@bravo @lumen</code>",
        reply_markup=cancel_kb(),
    )


@router.message(F.text == "✅ Проверить @")
@router.message(Command("check"))
async def on_check(m: Message, state: FSMContext):
    await state.set_state(S.check)
    await m.answer(
        "Отправь имя: <code>@bravo</code> или просто <code>bravo</code>",
        reply_markup=cancel_kb(),
    )


@router.message(F.text == "🎲 Рандом")
@router.message(Command("random"))
async def do_random(m: Message, state: FSMContext, checker: Checker):
    await state.clear()
    await m.answer("🎲 Генерирую и проверяю…")

    batch = random_batch(count=80)
    free, taken, errors_n = [], 0, 0

    for v in batch:
        status, wait = await checker.check(v)
        if status == "free":
            lo, hi = estimate(v)
            if hi > 0:
                free.append((v, lo, hi))
                add_top(v, lo, hi)
        elif status == "taken":
            taken += 1
        elif status == "flood":
            await m.answer(f"⏳ FloodWait {wait} сек. Останавливаюсь.")
            break
        else:
            errors_n += 1

    if not free:
        await m.answer(
            f"Проверил {len(batch)} имён.\n"
            f"🔒 Занятых: {taken} | ⚠️ Ошибок: {errors_n}\n\n"
            "Свободных не попало — жми ещё раз."
        )
        return

    free.sort(key=lambda x: x[2], reverse=True)
    top = free[:10]

    lines = [
        f"🎲 Проверил: <b>{len(batch)}</b>",
        f"✅ Свободно: <b>{len(free)}</b> · 🔒 Занято: <b>{taken}</b>"
        + (f" · ⚠️ {errors_n}" if errors_n else ""),
        "",
        "<i>Тапни по имени — скопируется. Вставь в настройки профиля:</i>",
        "",
    ]
    for i, (name, lo, hi) in enumerate(top, 1):
        lines.append(f"{i}. <code>{name}</code> — <b>${lo}–${hi}</b> · свободен ✅")

    await m.answer("\n".join(lines), reply_markup=main_menu())


@router.message(F.text == "📊 Топ дня")
@router.message(Command("top"))
async def cmd_top(m: Message, state: FSMContext):
    await state.clear()
    top = get_top_today()
    if not top:
        await m.answer("Сегодня ещё ничего не находили — жми 🔍 или 🎲.")
        return

    lines = [
        "📊 <b>Топ свободных за сегодня</b>\n",
        "<i>Тапни — скопируется:</i>\n",
    ]
    for i, (name, lo, hi) in enumerate(top[:15], 1):
        lines.append(f"{i}. <code>{name}</code> — ${lo}–${hi}")

    await m.answer("\n".join(lines), reply_markup=main_menu())


# ─── Обработчики ввода в состояниях (в самом конце!) ───
@router.message(S.search)
async def do_search(m: Message, state: FSMContext, checker: Checker):
    text = (m.text or "").strip().lower()
    await state.clear()

    variants = expand_template(text, 40) if "?" in text else from_word_variants(text, 40)
    if not variants:
        await m.answer(
            "Не получилось собрать варианты. Попробуй слово или шаблон (например, <code>shop</code> или <code>ab?de</code>).",
            reply_markup=main_menu(),
        )
        return

    await m.answer(f"🔎 Проверяю {len(variants)} вариантов…")

    free = []
    for v in variants:
        status, wait = await checker.check(v)
        if status == "free":
            lo, hi = estimate(v)
            if hi > 0:
                free.append((v, lo, hi))
                add_top(v, lo, hi)
        elif status == "flood":
            await m.answer(f"⏳ FloodWait {wait} сек. Останавливаюсь, попробуй позже.")
            break

    if not free:
        await m.answer("😕 Свободных вариантов не нашлось. Попробуй другое слово.", reply_markup=main_menu())
        return

    free.sort(key=lambda x: x[2], reverse=True)

    lines = [
        f"✅ Найдено свободных: <b>{len(free)}</b>\n",
        "<i>Тапни по имени — скопируется в буфер:</i>\n",
    ]
    for i, (name, lo, hi) in enumerate(free[:15], 1):
        lines.append(f"{i}. <code>{name}</code> — ${lo}–${hi}")

    await m.answer("\n".join(lines), reply_markup=main_menu())


@router.message(S.battle)
async def do_battle(m: Message, state: FSMContext, checker: Checker):
    parts = (m.text or "").split()
    await state.clear()

    if len(parts) != 2:
        await m.answer("Нужно ровно два имени через пробел.", reply_markup=main_menu())
        return

    a, b = parts[0].lstrip("@"), parts[1].lstrip("@")

    for name in (a, b):
        if not (5 <= len(name) <= 6 and name.isalpha()):
            await m.answer(
                f"⚠️ <code>{name}</code> не подходит: нужно 5–6 букв, только A–Z.",
                reply_markup=main_menu(),
            )
            return

    sa, _ = await checker.check(a)
    sb, _ = await checker.check(b)

    if sa != "free" and sb != "free":
        await m.answer("Оба имени недоступны — сравнивать нечего.", reply_markup=main_menu())
        return

    if sa != "free":
        lo, hi = estimate(b)
        await m.answer(
            f"🔒 <code>{a}</code> недоступен, вердикт не выношу.\n"
            f"✅ <code>{b}</code> свободен — ${lo}–${hi}",
            reply_markup=main_menu(),
        )
        return

    if sb != "free":
        lo, hi = estimate(a)
        await m.answer(
            f"🔒 <code>{b}</code> недоступен, вердикт не выношу.\n"
            f"✅ <code>{a}</code> свободен — ${lo}–${hi}",
            reply_markup=main_menu(),
        )
        return

    la, ha = estimate(a)
    lb, hb = estimate(b)
    winner = a if ha >= hb else b
    reason = explain(a, b)

    await m.answer(
        f"🥊 <b>Битва</b>\n\n"
        f"<code>{a}</code> — ${la}–${ha}\n"
        f"<code>{b}</code> — ${lb}–${hb}\n\n"
        f"🏆 Дороже: <code>{winner}</code>\n{reason}",
        reply_markup=main_menu(),
    )


@router.message(S.check)
async def do_check(m: Message, state: FSMContext, checker: Checker):
    name = (m.text or "").strip().lstrip("@")
    await state.clear()

    if not (5 <= len(name) <= 6 and name.isalpha()):
        await m.answer(
            "⚠️ Нужно 5–6 букв, только A–Z. 4 буквы в профиль поставить нельзя.",
            reply_markup=main_menu(),
        )
        return

    status, wait = await checker.check(name)

    if status == "flood":
        await m.answer(f"⏳ FloodWait {wait} сек.", reply_markup=main_menu())
        return
    if status == "invalid":
        await m.answer("❌ Некорректное имя.", reply_markup=main_menu())
        return
    if status == "error":
        await m.answer("⚠️ Не удалось проверить.", reply_markup=main_menu())
        return

    lo, hi = estimate(name)

    if status == "free":
        add_top(name, lo, hi)
        await m.answer(
            f"✅ <code>{name}</code> <b>свободен</b>\n"
            f"💰 Оценка: <b>${lo}–${hi}</b>\n\n"
            f"<i>Тапни — скопируй и вставь в профиль.</i>",
            reply_markup=main_menu(),
        )
    elif status == "taken":
        await m.answer(f"🔒 <code>{name}</code> <b>занят</b>", reply_markup=main_menu())
    else:
        await m.answer(f"🛒 <code>{name}</code> уже <b>на Fragment</b>", reply_markup=main_menu())


# ─────────────────────────── HTTP-ПИНГЕР ДЛЯ RENDER ───────────
web_runner: web.AppRunner | None = None


async def start_web_server():
    global web_runner

    async def handle(request):
        return web.Response(text="Bot is alive")

    app = web.Application()
    app.router.add_get("/", handle)
    app.router.add_get("/health", handle)

    web_runner = web.AppRunner(app)
    await web_runner.setup()

    port = int(os.getenv("PORT", "10000"))
    site = web.TCPSite(web_runner, "0.0.0.0", port)
    await site.start()
    print(f"HTTP health server запущен на порту {port}")


# ─────────────────────────── ЗАПУСК ───────────────────────────
async def main():
    await start_web_server()

    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode="HTML"),
    )
    dp = Dispatcher()

    checker = Checker()
    await checker.start()

    dp["checker"] = checker
    dp.include_router(router)

    print("Бот запущен. Жду сообщения…")
    try:
        await dp.start_polling(bot)
    finally:
        await checker.stop()
        if web_runner:
            await web_runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
