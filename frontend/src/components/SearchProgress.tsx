import { CheckCircle2, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import type { ProgressEvent } from "../types";

interface SearchProgressProps {
  events: ProgressEvent[];
  category: string;
  city: string;
}

const STAGES = [
  { key: "discovery_started", label: "Поиск источников" },
  { key: "site_progress", label: "Обход сайтов и подстраниц" },
  { key: "dadata_done", label: "Проверка ЕГРЮЛ (DaData)" },
  { key: "complete", label: "Скоринг и сохранение" },
];

export function SearchProgress({ events, category, city }: SearchProgressProps) {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    setElapsed(0);
    const id = window.setInterval(() => setElapsed((prev) => prev + 1), 1000);
    return () => window.clearInterval(id);
  }, [category, city]);

  const seenTypes = new Set(events.map((e) => e.event));
  const latest = events[events.length - 1];

  return (
    <div className="rounded-xl border border-teal-200 bg-teal-50/40 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <Loader2 className="h-4 w-4 animate-spin text-teal-600" />
          <p className="text-sm font-medium text-slate-900">
            Ищем и проверяем поставщиков: "{category}" ({city})
          </p>
        </div>
        <span className="text-xs font-medium text-slate-500 tabular-nums">{elapsed} сек.</span>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {STAGES.map((stage) => {
          const done = seenTypes.has(stage.key as ProgressEvent["event"]);
          return (
            <div
              key={stage.key}
              className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs ${
                done
                  ? "border-teal-300 bg-white font-medium text-teal-800"
                  : "border-slate-200 bg-white/60 text-slate-500"
              }`}
            >
              <CheckCircle2
                className={`h-3.5 w-3.5 shrink-0 ${done ? "text-teal-600" : "text-slate-300"}`}
              />
              <span className="truncate">{stage.label}</span>
            </div>
          );
        })}
      </div>

      {latest ? (
        <p className="mt-2.5 text-xs text-slate-600">{latest.message}</p>
      ) : null}

      {events.length > 0 ? (
        <div className="mt-2 max-h-28 space-y-1 overflow-y-auto rounded-lg border border-slate-200/80 bg-white px-3 py-2 text-[11px] text-slate-600">
          {events.slice(-8).map((ev, idx) => (
            <div key={`${ev.timestamp}-${idx}`} className="flex items-start gap-2">
              <span className="shrink-0 font-mono text-slate-400">
                {new Date(ev.timestamp).toLocaleTimeString("ru-RU", {
                  hour: "2-digit",
                  minute: "2-digit",
                  second: "2-digit",
                })}
              </span>
              <span>{ev.message}</span>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
