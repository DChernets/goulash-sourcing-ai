# Архитектура Goulash Sourcing AI (v1.0.0)

## 1. Общая схема конвейера

```mermaid
flowchart LR
    UI["React + TS + Tailwind SPA (6 тем, SaaS Auth)"] <-->|"REST + SSE (API v1.0.0)"| API["FastAPI (Python 3.13)"]
    API --> Pipe["SearchOrchestrator"]
    Pipe --> C1["WebDiscoveryConnector<br/>Gemini Search Grounding"]
    Pipe --> C2["GoogleMapsConnector<br/>локальные базы, адрес, рейтинг"]
    Pipe --> C3["B2BDirectoryConnector<br/>B2B-порталы и заводы РФ"]
    Pipe --> C4["SensorTelegramConnector<br/>v_goulash_food_offers (16 TG-чатов)"]
    Pipe -.->|"при TWOGIS_API_KEY"| C5["TwoGisConnector<br/>catalog.api.2gis.com"]
    C1 & C2 & C3 --> Merge["Дедупликация доменов + merge Maps meta"]
    Merge --> Crawl["Multi-page Crawler<br/>httpx + trafilatura + DOM"]
    Crawl --> Ext["Structured Extraction<br/>gemini-3.5-flash-lite"]
    Ext --> Val["Code Validators<br/>контакты, ИНН ФНС, цитаты, кириллизация адресов"]
    C4 & C5 --> Val
    Val --> DD["DaDataEnricher<br/>ЕГРЮЛ (статус, стаж, ОКВЭД) + ФИАС города"]
    DD --> Rev["Reputation Grounding<br/>отзывы, цитаты, прямые ссылки 2ГИС/Яндекс"]
    Rev --> Score["Deterministic Scorer (0-100 + разбор компонентов)"]
    Score --> DB[("SQLite (WAL)<br/>users, sessions, searches, suppliers, comparisons")]
    DB --> UI
    DB --> Dec["Decision Engine (gemini-3.5-flash)<br/>Side-by-side + RFQ без [указать ...]"]
```

---

## 2. Инженерные решения

1. **Параллельное обнаружение с ранней дедупликацией (`_merge_candidates_before_crawl`):**
   - `WebDiscoveryConnector`, `GoogleMapsConnector`, `B2BDirectoryConnector`, `SensorTelegramConnector` и `TwoGisConnector` запускаются параллельно через `asyncio.gather`.
   - Если один поставщик найден и в Web/B2B, и в Картах, домены схлопываются до краулинга: сайт обходится один раз, а карточка обогащается адресом, телефоном, рейтингом и числом отзывов с карт.
   - Локальные оптовые базы без собственного сайта не отбрасываются и не попадают в ошибки - они превращаются в полноценные карточки с подтверждённым телефоном, адресом на кириллице, рейтингом и проверкой в DaData по названию и городу.
2. **Очистка шума, Punycode и понятные ошибки обхода:**
   - Соцсети и агрегаторы с антибот-заглушками (`vk.ru`, `yandex.ru`, `2gis.ru`, `pulscen.ru`, `optlist.ru`, `avito.ru`, `ozon.ru`, `e1.ru`) фильтруются классификатором `classify_domain` до HTTP-обхода.
   - Технические сбои (`ssl_error`, `timeout`, `js_shell`, `bot_protected`, `http_error_403`) переводятся в понятные сообщения в интерфейсе.
   - Кириллические домены `.рф` в интерфейсе декодируются из Punycode (`xn--...xn--p1ai`) в читаемый вид (`живаярыба96.рф`), а обёрточные ссылки `2gis.ru/museum?return_url=...` разворачиваются в прямую страницу отзывов.

---

## 3. Детерминированные проверки кодом vs LLM

1. **Кодовая верификация контактов (`validate_and_clean_extraction`):** телефоны, email и ссылки `t.me/` / `wa.me/` принимаются только при наличии в сыром тексте источника или в `<a href>` DOM-ссылках. Telegram-хэндлы дополнительно классифицируются (`person`, `bot`, `channel`, `group`).
2. **Контрольная сумма ИНН ФНС (`validate_inn`, `inn_appears_in_text`):** проверяется алгоритм ФНС (10 и 12 цифр) и наличие ИНН в тексте сайта/поста.
3. **Верификация цитат и отзывов (`verify_evidence_quote`, `fetch_supplier_reputation`):** каждая цитата проверяется против текста источника, а конкретные `Примеры отзывов` (`ReviewSnippet`) жёстко привязываются к реальным grounded URL.
4. **Локализация адресов и фильтр цен (`localize_ru_address`, `clean_price_info`):** латинские адреса карт переводятся в кириллицу, а фразы без цифр и маркеров прайса отбрасываются.
5. **Чистый RFQ без заглушек (`strip_template_placeholders`):** структурные поля закупки и кодовый пост-фильтр гарантируют отсутствие `[указать ...]` скобок при генерации КП.

---

## 4. Sensor-интеграция и SaaS-доступ

- На хосте `sensor-vm` для проекта `#157` (`Goulash HoReCa - Поставщики продуктов и упаковки`) настроен мониторинг 16 профильных оптовых чатов и выполнен 14-дневный скан истории (`LeadScanJob`).
- Goulash читает данные под least-privilege ролью `goulash_reader` (`SELECT` только на view `public.v_goulash_food_offers`).
- Веб-доступ защищён сессионными cookie (`HttpOnly`, CSRF `Origin` проверка, throttling), разделён по пользовательским аккаунтам (регистрация, демо-вход и администрирование пользователей).
