# Архитектура Goulash Sourcing AI

## 1. Общая схема конвейера

```mermaid
flowchart LR
    UI["React + TS + Tailwind SPA (6 тем)"] <-->|"REST + SSE"| API["FastAPI (Python 3.13)"]
    API --> Pipe["SearchOrchestrator"]
    Pipe --> C1["WebDiscoveryConnector<br/>Gemini Search Grounding"]
    Pipe --> C2["GoogleMapsConnector<br/>адрес, телефон, рейтинг"]
    Pipe --> C3["B2BDirectoryConnector<br/>B2B-порталы и заводы"]
    Pipe --> C4["SensorTelegramConnector<br/>v_goulash_food_offers (16 TG-чатов)"]
    Pipe -.->|"при TWOGIS_API_KEY"| C5["TwoGisConnector<br/>catalog.api.2gis.com"]
    C1 & C2 & C3 --> Merge["Дедупликация доменов + merge Maps meta"]
    Merge --> Crawl["Multi-page Crawler<br/>httpx + trafilatura + DOM"]
    Crawl --> Ext["Structured Extraction<br/>gemini-3.5-flash-lite"]
    Ext --> Val["Code Validators<br/>контакты в тексте, ИНН ФНС, цитаты, дедуп"]
    C4 & C5 --> Val
    Val --> DD["DaDataEnricher<br/>ЕГРЮЛ: статус, стаж, ОКВЭД"]
    DD --> Score["Deterministic Scorer (0-100 + рейтинг)"]
    Score --> DB[("SQLite (WAL)<br/>searches, suppliers, comparisons")]
    DB --> UI
    DB --> Dec["Decision Engine (gemini-3.8-flash)<br/>Side-by-side + RFQ без шаблонных скобок"]
```

---

## 2. Инженерные решения

1. **Параллельное обнаружение с ранней дедупликацией (`_merge_candidates_before_crawl`):**
   - `WebDiscoveryConnector`, `GoogleMapsConnector`, `B2BDirectoryConnector`, `SensorTelegramConnector` и `TwoGisConnector` запускаются параллельно через `asyncio.gather`.
   - Если один поставщик найден и в Web/B2B, и в Google Maps, домены схлопываются до краулинга: сайт обходится один раз, а карточка обогащается адресом, телефоном, рейтингом и числом отзывов с карт.
   - Локальные оптовые базы в Google Maps без собственного сайта не отбрасываются и не попадают в ошибки - они сразу превращаются в полноценные карточки с подтверждённым телефоном, адресом, рейтингом и проверкой в DaData по названию + городу.
2. **Очистка шума и понятные ошибки обхода:**
   - Соцсети и агрегаторы с антибот-заглушками (`vk.ru`, `yandex.ru`, `2gis.ru`, `optlist.ru`, `pulscen.ru`, `avito.ru`, `ozon.ru`, `e1.ru`) фильтруются классификатором `classify_domain` до HTTP-обхода.
   - Технические сбои (`ssl_error`, `timeout`, `js_shell`, `bot_protected`, `http_error_403`) переводятся в человекочитаемые сообщения в интерфейсе.

---

## 3. Детерминированные проверки кодом vs LLM

1. **Кодовая верификация контактов (`validate_and_clean_extraction`):** телефоны, email и ссылки `t.me/` / `wa.me/` принимаются только если присутствуют в сыром тексте источника или в извлечённых `<a href>` DOM-ссылках. Ссылки `tg://resolve`, `telegram.me/` и `api.whatsapp.com/send` нормализуются в прямые кликабельные URL.
2. **Контрольная сумма ИНН ФНС (`validate_inn`, `inn_appears_in_text`):** проверяется алгоритм ФНС (10 и 12 цифр) и наличие цифр ИНН в тексте сайта/поста.
3. **Верификация цитат (`verify_evidence_quote`):** проверяет дословное/нормализованное совпадение каждой цитаты с текстом страницы.
4. **Фильтр маркетинговой воды в ценах (`clean_price_info`):** отбрасывает фразы без цифр и маркеров прайса.
5. **Чистый RFQ без заглушек (`strip_template_placeholders`):** промпт и кодовый пост-фильтр гарантируют отсутствие `[указать ...]` скобок при пустых полях.

---

## 4. Sensor-интеграция (опциональные 16 TG-чатов)

- На хосте `sensor-vm` для проекта `#157` (`Goulash HoReCa - Поставщики продуктов и упаковки`) настроен мониторинг 16 профильных оптовых чатов и выполнен 14-дневный скан истории (`LeadScanJob`).
- Goulash читает данные строго под least-privilege ролью `goulash_reader`, имеющей `SELECT` только на view `public.v_goulash_food_offers` (объединяет верифицированные лиды проекта и сообщения тех же 16 чатов без доступа к пользовательским сессиям или другим проектам Sensor).
