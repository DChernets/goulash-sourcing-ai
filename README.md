# Goulash Sourcing AI - поиск и проверка поставщиков HoReCa

Веб-сервис для закупщиков ресторанов доставки и сетей общепита (тестовое задание Goulash.tech): находит реальных оптовых поставщиков по категории товара и городу РФ, собирает коммерческие условия, проверяет юрлица в ЕГРЮЛ (DaData), подбирает реальные отзывы и явно подсказывает, с кем лучше связаться первым.

- **Прототип:** `https://goulash.sensor-tg.tech`
- **API / Swagger (`v1.0.0`):** `/docs` (`GET /healthz`, `/api/cities/suggest`, `/api/auth/*`, `/api/admin/users/*`, `POST /api/searches`, SSE `/api/searches/{id}/stream`, `POST /api/searches/{id}/refresh`, `GET /api/searches/{id}/export.csv`, `POST /api/suppliers/{id}/reviews`, `POST /api/suppliers/{id}/rfq`, `POST /api/compare`)

---

## Что закрывает решение (по ТЗ и сверх него)

1. **Мультиисточный поиск по категории и городу РФ (5 коннекторов + автоподсказка ФИАС):**
   - **Web (`WebDiscoveryConnector`):** веб-поиск через Gemini Search Grounding, резолв реальных URL, автоматическое отсечение соцсетей, СМИ и агрегаторов до обхода.
   - **Карты и справочники (`GoogleMapsConnector`):** локальные оптовые базы, склады и дистрибьюторы (адрес на кириллице, телефон, сайт, рейтинг и отзывы).
   - **B2B-площадки (`B2BDirectoryConnector`):** поиск по читаемым B2B-порталам (`supl.biz`, `agroserver.ru`, `foodmarkets.ru`, `meatinfo.ru`, `milknet.ru` и др.) и сайтам заводов.
   - **Telegram · Sensor (`SensorTelegramConnector`):** свежие продающие офферы и верифицированные лиды из 16 оптовых и HoReCa Telegram-чатов через read-only Postgres View `public.v_goulash_food_offers`.
   - **2GIS Places API (`TwoGisConnector`):** опциональный коннектор к `catalog.api.2gis.com/3.0/items` при наличии `TWOGIS_API_KEY`.
   - **Автоподсказка городов:** быстрый выбор города РФ через `GET /api/cities/suggest` (DaData ФИАС).
2. **Сбор, кодовая верификация и репутация:**
   - Асинхронный краулер обходит главную и до 4 подстраниц (`/contacts`, `/delivery`, `/price`, `/requisites` / `/privacy`), распознаёт JS/антибот-заглушки и объединяет данные сайтов с карточками карт.
   - **Жёсткая проверка контактов и фактов кодом (`backend/pipeline/validators.py`):** телефоны, email и ссылки Telegram/WhatsApp принимаются только при наличии в тексте/DOM источника; Telegram-контакты проверяются на тип (`person` / `bot` / `channel`); 10/12-значные ИНН проверяются по контрольной сумме ФНС и тексту; цитаты верифицируются по первоисточнику; домены `.рф` декодируются из Punycode.
   - **DaData (ЕГРЮЛ):** статус юрлица, возраст на рынке, ОКВЭД и руководитель.
   - **Отзывы и примеры мнений (`backend/pipeline/reviews.py`):** конкретные выдержки отзывов (`Примеры отзывов`) с автором, датой и прямыми ссылками на Яндекс Карты и 2ГИС.
3. **Помощь в решении, с кем связаться первым:**
   - **Блок рекомендации «Кому написать первым» (`DecisionBanner`):** выделяет лидера #1 и запасного #2 с конкретными причинами и планом доуточнения.
   - **Приоритеты выбора, сравнение и фильтры:** 4 профиля («Сбалансированный», «Надёжность и ЕГРЮЛ», «Цена и MOQ», «Быстрый контакт»), AI-сравнение 2-4 поставщиков и фильтры (ЕГРЮЛ, TG/WA, документы, MOQ).
   - **Прозрачный разбор оценки (`ScoreBreakdownPopover`):** детализация по всем 5 критериям (`0-100`).
   - **Готовый запрос КП (RFQ):** структурированные поля закупки без плейсхолдеров `[указать ...]`, прямой переход в Telegram / WhatsApp / Email, заметки, статусы, CSV-экспорт, 6 тем оформления и изолированные SaaS-аккаунты.

---

## Быстрый старт локально

Требования: Python 3.13 (`uv`), Node.js 22+ (`npm`), ключи `GEMINI_API_KEY` и `DADATA_API_KEY` (опционально `SENSOR_READONLY_DATABASE_URL`, `TWOGIS_API_KEY`).

```bash
cp .env.example .env
# заполнить ключи в .env

uv sync
cd frontend && npm ci && npm run build && cd ..

# (опционально) загрузить пресеты в SQLite
uv run python scripts/seed_presets.py --reset

# запуск сервера
uv run uvicorn backend.main:app --host 127.0.0.1 --port 8096
```

### Тесты и линтер

```bash
uv run ruff check backend tests scripts
uv run pytest -q
```

---

## Честные ограничения

- **Закрытые оптовые прайсы:** часть поставщиков указывает «прайс по запросу». Сервис не выдумывает цены, фиксирует пробел и автоматически включает его в текст запроса КП.
- **Ограничения антибот-площадок и 2GIS API:** часть агрегаторов (`yandex.ru`, `2gis.ru`, `pulscen.ru`, `optlist.ru`) блокирует прямой HTTP-обход, а в 2GIS Places API расширенные контакты (`contact_groups`) зависят от коммерческого тарифа. Поэтому локальный геопоиск по умолчанию работает через `GoogleMapsConnector` + `WebDiscoveryConnector`, а 2GIS API подключается опционально при наличии ключа. Подробнее см. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
