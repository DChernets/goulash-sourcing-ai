import { Database, Layers, ShieldCheck, Sparkles, X } from "lucide-react";

interface ArchitectureModalProps {
  open: boolean;
  onClose: () => void;
}

export function ArchitectureModal({ open, onClose }: ArchitectureModalProps) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[var(--overlay)] p-4"
      onClick={onClose}
    >
      <div
        className="flex max-h-[90vh] w-full max-w-3xl flex-col rounded-2xl border border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text)] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-[var(--card-border)] px-5 py-4">
          <div>
            <h2 className="text-base font-bold text-[var(--text)]">
              Как устроен Goulash Sourcing AI
            </h2>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              Пайплайн от поискового запроса по городу РФ до решения, кому написать первым
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Закрыть описание сервиса"
            className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4 text-xs leading-relaxed text-[var(--text)]">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5">
              <div className="flex items-center gap-2 font-bold text-[var(--text)]">
                <Sparkles className="h-4 w-4 text-[var(--c-link)]" />
                <span>1. Мультиисточный поиск по РФ (4+ канала)</span>
              </div>
              <p className="mt-1.5 text-[var(--text-muted)]">
                Города подсказываются через DaData ФИАС. Параллельно работают: поиск по сайтам
                компаний (Web), <strong>Карты и справочники</strong> (локальные оптовые базы,
                склады и опционально 2ГИС API), <strong>российские B2B-каталоги</strong>{" "}
                (Supl.biz, Agroserver, Foodmarkets, Meatinfo, Milknet и др.) и{" "}
                <strong>16 оптовых Telegram-чатов Sensor</strong>.
              </p>
            </div>

            <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5">
              <div className="flex items-center gap-2 font-bold text-[var(--text)]">
                <ShieldCheck className="h-4 w-4 text-[var(--c-green)]" />
                <span>2. Кодовая верификация и очистка данных</span>
              </div>
              <p className="mt-1.5 text-[var(--text-muted)]">
                Телефоны, email, кликабельные WhatsApp/Telegram (с проверкой типа: личный контакт,
                бот или канал), ИНН ФНС и цитаты сверяются с текстом и DOM источника. Кириллические{" "}
                <code className="rounded bg-[var(--veil)] px-1 py-0.5">.рф</code>-домены
                декодируются из Punycode, а адреса с карт приводятся к кириллице.
              </p>
            </div>

            <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5">
              <div className="flex items-center gap-2 font-bold text-[var(--text)]">
                <Database className="h-4 w-4 text-[var(--c-sky)]" />
                <span>3. ЕГРЮЛ (DaData) и живые отзывы</span>
              </div>
              <p className="mt-1.5 text-[var(--text-muted)]">
                По ИНН или названию с городом подтягиваются статус ЕГРЮЛ, стаж, ОКВЭД и
                руководитель (риск-штраф -40 при ликвидации). Для Топ-3 и по кнопке{" "}
                <strong>«Обновить отзывы»</strong> собираются реальные выдержки отзывов с
                прямыми ссылками на Яндекс Карты и 2ГИС.
              </p>
            </div>

            <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5">
              <div className="flex items-center gap-2 font-bold text-[var(--text)]">
                <Layers className="h-4 w-4 text-[var(--c-amber)]" />
                <span>4. Решение, AI-сравнение и прямой RFQ</span>
              </div>
              <p className="mt-1.5 text-[var(--text-muted)]">
                Блок «Кому написать первым» ранжирует кандидатов под 4 приоритета закупщика с
                прозрачным разбором балла 0-100 и AI-сравнением Топ-4. Генератор КП подставляет
                объём, город и требования без заглушек и открывает Telegram/WhatsApp/Email в один
                клик. Поддерживаются статусы, заметки, экспорт CSV, 6 тем и изолированные аккаунты.
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5">
            <div className="font-bold text-[var(--text)]">
              Интеграция с ERP Goulash через REST / SSE API v1.0.0
            </div>
            <p className="mt-1 text-[var(--text-muted)]">
              Веб-интерфейс закрывает ежедневную работу закупщика, а типизированный OpenAPI{" "}
              <a
                href="/docs"
                target="_blank"
                rel="noreferrer"
                className="font-semibold text-[var(--c-link)] underline underline-offset-2"
              >
                /docs
              </a>{" "}
              позволяет встроить автоподсказку городов, поиск, SSE-стрим прогресса, скоринг, отзывы
              и генерацию RFQ напрямую в Goulash ERP.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
