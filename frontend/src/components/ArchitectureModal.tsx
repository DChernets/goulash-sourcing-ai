import { Database, Layers, ShieldCheck, Sparkles, X } from "lucide-react";

interface ArchitectureModalProps {
  open: boolean;
  onClose: () => void;
}

export function ArchitectureModal({ open, onClose }: ArchitectureModalProps) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4" onClick={onClose}>
      <div
        className="flex max-h-[90vh] w-full max-w-3xl flex-col rounded-2xl bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Как устроен Goulash Sourcing AI
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Архитектура конвейера от поискового запроса до решения, с кем связываться первым
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Закрыть описание архитектуры"
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4 text-xs leading-relaxed text-slate-700">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-slate-200 p-3.5">
              <div className="flex items-center gap-2 font-semibold text-slate-900">
                <Sparkles className="h-4 w-4 text-teal-600" />
                <span>1. Multi-source Discovery</span>
              </div>
              <p className="mt-1.5 text-slate-600">
                Gemini Search Grounding находит реальные B2B-домены под товар и город, а коннектор{" "}
                <strong>Telegram · Sensor</strong> параллельно ищет свежие предложения в
                оптовых и HoReCa Telegram-чатах (16 профильных чатов в мониторинге). Далее краулер
                забирает главную и до 4 подстраниц сайтов.
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 p-3.5">
              <div className="flex items-center gap-2 font-semibold text-slate-900">
                <ShieldCheck className="h-4 w-4 text-emerald-600" />
                <span>2. Кодовые проверки (без галлюцинаций)</span>
              </div>
              <p className="mt-1.5 text-slate-600">
                Каждая извлечённая карточка проходит детерминированную проверку кодом: контрольная
                сумма ИНН ФНС (10/12 цифр), сверка цитат с реальным текстом страниц, нормализация
                телефонов и фильтрация маркетинговой воды вместо цен.
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 p-3.5">
              <div className="flex items-center gap-2 font-semibold text-slate-900">
                <Database className="h-4 w-4 text-sky-600" />
                <span>3. Обогащение через DaData (ЕГРЮЛ)</span>
              </div>
              <p className="mt-1.5 text-slate-600">
                По подтверждённому ИНН (или однозначному юрлицу + городу) подтягиваются статус в
                ЕГРЮЛ, возраст компании, ОКВЭД и руководитель. Проблемные юрлица получают явный
                риск-флаг и штраф к скорингу.
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 p-3.5">
              <div className="flex items-center gap-2 font-semibold text-slate-900">
                <Layers className="h-4 w-4 text-amber-600" />
                <span>4. Поддержка решения и расширяемость</span>
              </div>
              <p className="mt-1.5 text-slate-600">
                Детерминированный скоринг (0-100), сравнение 2-4 поставщиков side-by-side и
                генератор адресного запроса КП только на недостающие поля. Архитектура коннекторов
                готова к подключению 2GIS, Telegram-чатов (Sensor) и базы поставщиков ERP Goulash.
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
            <div className="font-semibold text-slate-900">Почему выбран веб-интерфейс + REST/SSE API</div>
            <p className="mt-1 text-slate-600">
              Закупщику ресторана нужно сравнивать несколько поставщиков таблицей, проверять
              основания и вести шортлист с заметками - для этого веб-таблица объективно удобнее
              чата. При этом бэкенд отдаёт открытый REST API (`/docs`), чтобы модуль можно было
              встроить прямо в интерфейс Goulash ERP или вызывать агентами.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
