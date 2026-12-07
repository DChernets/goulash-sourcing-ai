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
              Пайплайн от поискового запроса до решения, кому из поставщиков написать первым
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Закрыть описание архитектуры"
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
                <span>1. Мультиисточный поиск (4+ канала)</span>
              </div>
              <p className="mt-1.5 text-[var(--text-muted)]">
                Параллельно работают: поиск по сайтам компаний (Web),{" "}
                <strong>Карты и справочники</strong> (опционально 2ГИС API и геопоиск баз и
                складов с телефоном и рейтингом),{" "}
                <strong>российские B2B-каталоги</strong> (Supl.biz, Agroserver, Pulscen, Optlist,
                Foodmarkets, Яндекс.Карты/2ГИС), а также живые офферы из Telegram-чатов{" "}
                <strong>Sensor</strong>. Для Топ-3 автоматически проверяются отзывы в сети.
              </p>
            </div>

            <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5">
              <div className="flex items-center gap-2 font-bold text-[var(--text)]">
                <ShieldCheck className="h-4 w-4 text-[var(--c-green)]" />
                <span>2. Кодовая верификация фактов</span>
              </div>
              <p className="mt-1.5 text-[var(--text-muted)]">
                Телефоны, email, Telegram/WhatsApp ссылки, ИНН (контрольная сумма ФНС 10/12 цифр) и
                цитаты проверяются кодом против реального текста и DOM-ссылок страницы. Выдуманные LLM
                контакты и рекламная вода вместо цен отбрасываются автоматически.
              </p>
            </div>

            <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5">
              <div className="flex items-center gap-2 font-bold text-[var(--text)]">
                <Database className="h-4 w-4 text-[var(--c-sky)]" />
                <span>3. Проверка ЕГРЮЛ (DaData)</span>
              </div>
              <p className="mt-1.5 text-[var(--text-muted)]">
                По подтверждённому ИНН или названию с привязкой к городу подтягиваются статус в ЕГРЮЛ,
                стаж компании, основной ОКВЭД и руководитель. Организации в ликвидации/банкротстве
                получают явный риск-флаг и штраф -40 баллов.
              </p>
            </div>

            <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5">
              <div className="flex items-center gap-2 font-bold text-[var(--text)]">
                <Layers className="h-4 w-4 text-[var(--c-amber)]" />
                <span>4. Помощь в решении и прямой RFQ</span>
              </div>
              <p className="mt-1.5 text-[var(--text-muted)]">
                Блок "Кому написать первым" ранжирует поставщиков под выбранный приоритет закупщика
                (Сбалансированный / Надёжность / Цена и MOQ / Быстрый контакт). По каждому баллу
                доступен пошаговый разбор, а запрос КП открывает Telegram/WhatsApp/Email в один клик.
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5">
            <div className="font-bold text-[var(--text)]">Интеграция с ERP Goulash через REST / SSE</div>
            <p className="mt-1 text-[var(--text-muted)]">
              Веб-интерфейс решает ежедневную работу закупщика, а открытый OpenAPI (`/docs`) позволяет
              встроить поиск, скоринг и генерацию RFQ прямо в интерфейс закупщика внутри Goulash ERP.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
