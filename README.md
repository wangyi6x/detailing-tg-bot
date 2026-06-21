# Detailing Bot

Telegram-бот для детейлинг-центров: менеджер кидает фото машины клиента → бот возвращает рендер «как будет выглядеть» в матовом чёрном, с другими дисками или без хрома. Один проход — ~15-30 секунд, стоимость ~$0.04 за рендер.

Под капотом — [KIE.ai](https://kie.ai/) `nano-banana-2` (Gemini 2.5 Flash Image Edit). Это **image-edit** модель, не image-generation — она держит исходную геометрию кузова строго, не «плывёт» по форме как Stable Diffusion + ControlNet.

## Что умеет

- 🎨 Перекраска кузова в один из 6 пресетных цветов или произвольный текстовый цвет
- 🛞 Замена дисков (3 пресета: BBS, чёрные глянец, бронзовые форжед)
- ✨ Удаление хрома (антихром-эффект)
- 🎯 «Все 3 варианта сразу» — три комбинации параллельно через `asyncio.gather`

## Стек

- Python 3.10+
- [aiogram 3.x](https://docs.aiogram.dev/) — Telegram Bot API
- KIE.ai REST — генерация (вызовы через stdlib `urllib`, без зависимостей сверх aiogram)
- SQLite — логи и общая квота
- `python-dotenv` — конфиг

Никакого GPU, очередей, Docker, Redis. Один процесс на любом VPS за 200-400 ₽/мес.

## Запуск

```bash
git clone <repo>
cd detailing-bot
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# заполнить TG_BOT_TOKEN (у @BotFather) и KIE_API_KEY (на kie.ai)
python main.py
```

## Структура

```
main.py        — aiogram-хендлеры + FSM (menu / color / color_custom / wheels)
kie.py         — клиент KIE.ai: upload + createTask + poll + download
prompts.py     — пресеты цветов/дисков + промпт-шаблоны
quota.py       — SQLite-лог и общий счётчик использованных рендеров
log.db         — создаётся автоматически
```

## Грабли при сборке

**Cloudflare 1010 на KIE.ai с дефолтным User-Agent.** Питоновский `urllib` по умолчанию шлёт `User-Agent: Python-urllib/3.X` — KIE.ai/Cloudflare блокируют моментально. Лечится одной строкой: `Mozilla/5.0 (...)`. Большинство CDN и LLM-провайдеров не любят питон-юзер-агенты.

**Имя модели.** `google/nano-banana-pro` → 422 (не существует). Рабочие имена:
- `nano-banana-2` (свежий, лучший для image edit) — **без** префикса
- `google/nano-banana` (старый Gemini Flash Image) — **с** префиксом

В документации KIE это неочевидно — нашли перебором.

**Почему не Stable Diffusion + ControlNet?**
- GPU-сервер 3-5к ₽/мес постоянно
- Тонкие промпты под каждый тип кузова (хэтчбек ≠ седан ≠ кроссовер)
- Геометрия кузова «плывёт» — фары не на месте, решётка теряется
- Время инференса 30-60 секунд на 1 рендер

Nano Banana 2 как image-edit модель держит геометрию строго и стоит $0.04 за рендер. На smoke-тесте с Mustang: оригинальная наклейка «STEEDA» на лобовом не пропала, фары не сдвинулись, диски на месте.

## Демо-квота

Чтобы случайные посетители не сожгли весь KIE-счёт, есть **общий** лимит рендеров (`QUOTA_LIMIT` в `.env`). Считается по строкам `log` где `action LIKE 'render_%'` и `cost_rub > 0`. Неудачный рендер квоту не списывает.

Для прода — заменить на per-tenant квоту через `studios`/`managers` таблицы (они уже создаются в `quota.py`).

## Multi-tenant (для продакшена)

Заготовлены таблицы `studios` и `managers`. В демо есть одна студия с id=1 («Demo Detailing Studio»). Чтобы развернуть на сеть из 10-20 точек:

1. Добавить команду `/add_studio` для суперадмина
2. Привязывать `managers.studio_id` при первом входе менеджера по invite-коду
3. Включить `studio_id` в логи рендеров
4. Выгрузка лога по студии в CSV

Один процесс — много студий.

## Что в репо НЕ попадает

- `.env` (токены)
- `log.db` (личные данные пользователей)

См. `.gitignore`.

## Лицензия

MIT — копируй, форкай, ставь себе в детейлинг-центр.
