import { CheckCircle2, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import type { ProgressEvent } from "../types";

interface SearchProgressProps {
  events: ProgressEvent[];
  category: string;
  city: string;
}

const STAGES = [
  { key: "discovery_started", label: "Web, Карты и B2B" },
  { key: "site_progress", label: "Обход сайтов и чатов" },
  { key: "dadata_done", label: "Проверка ЕГРЮЛ (DaData)" },
  { key: "complete", label: "Скоринг и выдача" },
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
    <div className="rounded-xl border border-[var(--primary-border)] bg-[var(--card-bg)] p-4 shadow-[0_4px_18px_var(--shadow)]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <Loader2 className="h-4 w-4 animate-spin text-[var(--primary)]" />
          <p className="text-sm font-semibold text-[var(--text)]">
            Ищем и проверяем поставщиков: "{category}" ({city})
          </p>
        </div>
        <span className="mono-nums text-xs font-semibold text-[var(--text-muted)]">
          {elapsed} сек.
        </span>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {STAGES.map((stage) => {
          const done = seenTypes.has(stage.key as ProgressEvent["event"]);
          return (
            <div
              key={stage.key}
              className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs ${
                done
                  ? "border-[var(--primary-border)] bg-[var(--primary-soft)] font-semibold text-[var(--text)]"
                  : "border-[var(--card-border)] bg-[var(--surface)] text-[var(--text-muted)]"
              }`}
            >
              <CheckCircle2
                className={`h-3.5 w-3.5 shrink-0 ${done ? "text-[var(--c-green)]" : "text-[var(--text-dim)]"}`}
              />
              <span className="truncate">{stage.label}</span>
            </div>
          );
        })}
      </div>

      {latest ? (
        <p className="mt-2.5 text-xs text-[var(--text-muted)]">{latest.message}</p>
      ) : null}

      {events.length > 0 ? (
        <div className="mt-2 max-h-28 space-y-1 overflow-y-auto rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-3 py-2 text-[11px] text-[var(--text-muted)]">
          {events.slice(-8).map((ev, idx) => (
            <div key={`${ev.timestamp}-${idx}`} className="flex items-start gap-2">
              <span className="mono-nums shrink-0 text-[var(--text-dim)]">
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
