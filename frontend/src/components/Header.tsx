import { BookOpen, CheckCircle2, Code2, ShieldAlert } from "lucide-react";
import type { HealthResponse } from "../types";

interface HeaderProps {
  health: HealthResponse | null;
  onOpenArchitecture: () => void;
}

export function Header({ health, onOpenArchitecture }: HeaderProps) {
  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-teal-600 text-sm font-bold text-white">
            G
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-base font-semibold tracking-tight text-slate-900">
                Goulash Sourcing AI
              </span>
              <span className="hidden rounded-full border border-teal-200 bg-teal-50 px-2 py-0.5 text-[11px] font-medium text-teal-700 sm:inline-flex">
                HoReCa Procurement
              </span>
            </div>
            <p className="text-xs text-slate-500">
              Поиск, проверка по ЕГРЮЛ и выбор поставщиков для ресторанов доставки
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {health ? (
            <>
              <div
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
                  health.dadata_configured
                    ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                    : "border-amber-200 bg-amber-50 text-amber-700"
                }`}
                title="Статус проверки контрагентов через DaData API"
              >
                {health.dadata_configured ? (
                  <CheckCircle2 className="h-3.5 w-3.5" />
                ) : (
                  <ShieldAlert className="h-3.5 w-3.5" />
                )}
                <span>{health.dadata_configured ? "ЕГРЮЛ (DaData)" : "DaData откл."}</span>
              </div>
              {health.sensor_configured ? (
                <div
                  className="inline-flex items-center gap-1.5 rounded-full border border-cyan-200 bg-cyan-50 px-2.5 py-1 text-xs font-medium text-cyan-800"
                  title="Подключен мониторинг оптовых Telegram-чатов через Sensor"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  <span>Telegram (Sensor)</span>
                </div>
              ) : null}
            </>
          ) : null}

          <button
            type="button"
            onClick={onOpenArchitecture}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
          >
            <BookOpen className="h-3.5 w-3.5 text-teal-600" />
            <span>Как устроен сервис</span>
          </button>

          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50"
            title="Swagger / OpenAPI спецификация для интеграции с ERP"
          >
            <Code2 className="h-3.5 w-3.5 text-slate-500" />
            <span>API</span>
          </a>
        </div>
      </div>
    </header>
  );
}
