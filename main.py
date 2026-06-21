"""Detailing Bot — фото машины → варианты цвета кузова / дисков / антихрома.

Stack: aiogram 3.x + KIE.ai nano-banana-2 (Gemini 2.5 Flash Image Edit).
Запуск: `python main.py` (нужны TG_BOT_TOKEN и KIE_API_KEY в .env).
"""
from __future__ import annotations

import asyncio
import logging
import os
from io import BytesIO

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BufferedInputFile,
    InputMediaPhoto,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from dotenv import load_dotenv

from kie import KieClient
from prompts import (
    ACTIONS,
    COLORS,
    TRIPLE_PRESETS,
    WHEELS,
    antichrome_prompt,
    color_prompt,
    wheels_prompt,
)
from quota import Quota

load_dotenv()
TG_TOKEN = os.environ["TG_BOT_TOKEN"]
KIE_API_KEY = os.environ["KIE_API_KEY"]
QUOTA_LIMIT = int(os.environ.get("QUOTA_LIMIT", "5"))
COST_PER_RENDER_RUB = float(os.environ.get("COST_PER_RENDER_RUB", "3.0"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("detailing-bot")

bot = Bot(token=TG_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN))
dp = Dispatcher(storage=MemoryStorage())
kie = KieClient(api_key=KIE_API_KEY)
quota = Quota(path="log.db", limit=QUOTA_LIMIT)


class S(StatesGroup):
    menu = State()
    color = State()
    color_custom = State()
    wheels = State()


def _kb(rows: list[list[str]]) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t) for t in row] for row in rows],
        resize_keyboard=True,
    )


def _menu_kb() -> ReplyKeyboardMarkup:
    return _kb([[ACTIONS[0]], [ACTIONS[1]], [ACTIONS[2]], [ACTIONS[3]]])


def _quota_line() -> str:
    return f"\n\n_Демо-квота: осталось {quota.left()} из {quota.limit} рендеров._"


@dp.message(Command("start"))
async def cmd_start(msg: Message, state: FSMContext) -> None:
    await state.clear()
    text = (
        "🚗 *Детейлинг-демо*\n\n"
        "Пришлите фото машины *в профиль* при дневном свете.\n"
        "Я верну варианты — цвет кузова, диски, антихром.\n\n"
        "Рендер — `nano-banana-2` через KIE.ai, ~15-30 сек на вариант."
        + _quota_line()
    )
    await msg.answer(text, reply_markup=ReplyKeyboardRemove())


@dp.message(Command("reset"))
async def cmd_reset(msg: Message, state: FSMContext) -> None:
    await state.clear()
    await msg.answer("Сбросил. Пришлите новое фото.", reply_markup=ReplyKeyboardRemove())


@dp.message(F.photo)
async def on_photo(msg: Message, state: FSMContext) -> None:
    file = await bot.get_file(msg.photo[-1].file_id)
    buf = BytesIO()
    await bot.download_file(file.file_path, destination=buf)
    image_bytes = buf.getvalue()

    filename = f"u{msg.from_user.id}_{msg.message_id}.jpg"
    try:
        ref_url = await kie.upload(image_bytes, filename=filename)
    except Exception as e:
        log.exception("upload to KIE failed")
        await msg.answer(f"⚠️ Не смог загрузить фото в KIE: {e}")
        return

    await state.set_state(S.menu)
    await state.update_data(ref_url=ref_url)
    quota.log(msg.from_user.id, "upload_photo", 0.0, filename)
    await msg.answer("✅ Фото принято. Что делаем?" + _quota_line(), reply_markup=_menu_kb())


# --- helpers для двухфазного ответа ---
async def _quota_blocked(msg: Message) -> None:
    await msg.answer(
        f"🛑 *Демо-квота исчерпана* ({quota.limit}/{quota.limit} рендеров).\n\n"
        "Это демо для отклика — лимит общий. Поднимите `QUOTA_LIMIT` в `.env` и перезапустите.",
        reply_markup=_menu_kb(),
    )


async def _render_one(
    msg: Message,
    ref_url: str,
    prompt: str,
    label: str,
    emoji: str,
    action: str,
) -> None:
    """Двухфазно: '⏳' → результат. Квота списывается только при успехе."""
    if quota.left() <= 0:
        await _quota_blocked(msg)
        return
    waiting = await msg.answer(f"⏳ Рендерю «{label}», ~15-30 сек...")
    img = await kie.render(ref_url, prompt)
    if img is None:
        await waiting.edit_text(f"⚠️ Рендер «{label}» не получился. Жмите ещё раз (квота не списана).")
        return
    quota.log(msg.from_user.id, action, COST_PER_RENDER_RUB, label)
    await waiting.delete()
    await msg.answer_photo(
        BufferedInputFile(img, filename=f"{action}.png"),
        caption=f"{emoji} {label}" + _quota_line(),
        reply_markup=_menu_kb(),
    )


async def _render_triple(msg: Message, ref_url: str) -> None:
    left = quota.left()
    if left <= 0:
        await _quota_blocked(msg)
        return
    if left < 3:
        await msg.answer(
            f"⚠️ На «3 варианта сразу» нужно 3 ед. квоты, осталось {left}. "
            "Выберите один вариант кнопкой ниже.",
            reply_markup=_menu_kb(),
        )
        return
    waiting = await msg.answer("⏳ Рендерю 3 варианта параллельно, ~30-60 сек...")
    results = await asyncio.gather(*[kie.render(ref_url, p) for _, p in TRIPLE_PRESETS])
    media: list[InputMediaPhoto] = []
    captions: list[str] = []
    for (label, _), img in zip(TRIPLE_PRESETS, results):
        if img is None:
            continue
        quota.log(msg.from_user.id, "render_triple_item", COST_PER_RENDER_RUB, label)
        media.append(InputMediaPhoto(media=BufferedInputFile(img, filename=f"{label}.png")))
        captions.append(label)
    await waiting.delete()
    if not media:
        await msg.answer(
            "⚠️ Все 3 рендера упали. Попробуйте ещё раз (квота не списана).",
            reply_markup=_menu_kb(),
        )
        return
    await msg.answer_media_group(media=media)
    await msg.answer(
        "🎯 3 варианта:\n" + "\n".join(f"• {c}" for c in captions) + _quota_line(),
        reply_markup=_menu_kb(),
    )


# --- меню действий ---
@dp.message(S.menu, F.text == ACTIONS[0])
async def menu_color(msg: Message, state: FSMContext) -> None:
    await state.set_state(S.color)
    rows = [
        ["Матовый чёрный", "Серый Нардо"],
        ["Изумруд", "Красный глянец"],
        ["Белый глянец", "Синий электрик"],
        ["Свой цвет (текстом)"],
        ["← Назад"],
    ]
    await msg.answer("Выберите цвет:", reply_markup=_kb(rows))


@dp.message(S.menu, F.text == ACTIONS[1])
async def menu_wheels(msg: Message, state: FSMContext) -> None:
    await state.set_state(S.wheels)
    rows = [[w] for w in WHEELS] + [["← Назад"]]
    await msg.answer("Выберите диски:", reply_markup=_kb(rows))


@dp.message(S.menu, F.text == ACTIONS[2])
async def menu_antichrome(msg: Message, state: FSMContext) -> None:
    data = await state.get_data()
    ref_url = data.get("ref_url")
    if not ref_url:
        await msg.answer("Сначала пришлите фото машины.", reply_markup=ReplyKeyboardRemove())
        await state.clear()
        return
    await _render_one(msg, ref_url, antichrome_prompt(), "Антихром", "✨", "render_antichrome")


@dp.message(S.menu, F.text == ACTIONS[3])
async def menu_triple(msg: Message, state: FSMContext) -> None:
    data = await state.get_data()
    ref_url = data.get("ref_url")
    if not ref_url:
        await msg.answer("Сначала пришлите фото машины.", reply_markup=ReplyKeyboardRemove())
        await state.clear()
        return
    await _render_triple(msg, ref_url)


# --- выбор цвета ---
@dp.message(S.color, F.text == "← Назад")
async def color_back(msg: Message, state: FSMContext) -> None:
    await state.set_state(S.menu)
    await msg.answer("Что делаем?", reply_markup=_menu_kb())


@dp.message(S.color, F.text == "Свой цвет (текстом)")
async def color_custom_prompt(msg: Message, state: FSMContext) -> None:
    await state.set_state(S.color_custom)
    await msg.answer(
        "Опишите цвет (например, «фисташковый матовый» или «royal blue gloss»):",
        reply_markup=ReplyKeyboardRemove(),
    )


@dp.message(S.color)
async def color_pick(msg: Message, state: FSMContext) -> None:
    name = (msg.text or "").strip()
    if name not in COLORS:
        await msg.answer("Не понял цвет, попробуйте кнопкой.")
        return
    data = await state.get_data()
    ref_url = data["ref_url"]
    await state.set_state(S.menu)
    await _render_one(msg, ref_url, color_prompt(COLORS[name]), name, "🎨", "render_color")


@dp.message(S.color_custom)
async def color_custom_pick(msg: Message, state: FSMContext) -> None:
    descr = (msg.text or "").strip()
    if not descr:
        await msg.answer("Пустой текст. Опишите цвет словами.")
        return
    data = await state.get_data()
    ref_url = data["ref_url"]
    await state.set_state(S.menu)
    await _render_one(msg, ref_url, color_prompt(descr), descr, "🎨", "render_color_custom")


# --- выбор дисков ---
@dp.message(S.wheels, F.text == "← Назад")
async def wheels_back(msg: Message, state: FSMContext) -> None:
    await state.set_state(S.menu)
    await msg.answer("Что делаем?", reply_markup=_menu_kb())


@dp.message(S.wheels)
async def wheels_pick(msg: Message, state: FSMContext) -> None:
    name = (msg.text or "").strip()
    if name not in WHEELS:
        await msg.answer("Выберите кнопкой.")
        return
    data = await state.get_data()
    ref_url = data["ref_url"]
    await state.set_state(S.menu)
    await _render_one(msg, ref_url, wheels_prompt(WHEELS[name]), name, "🛞", "render_wheels")


# --- fallback ---
@dp.message()
async def fallback(msg: Message, state: FSMContext) -> None:
    current = await state.get_state()
    if current is None:
        await msg.answer("Пришлите фото машины (в профиль, дневной свет) или /start.")
    else:
        await msg.answer("Жмите кнопку или /reset чтобы начать заново.")


async def main() -> None:
    log.info("Detailing bot starting, quota limit=%d, used=%d", quota.limit, quota.used())
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
