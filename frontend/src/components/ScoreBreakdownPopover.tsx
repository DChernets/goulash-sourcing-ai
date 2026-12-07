import { AlertTriangle, ChevronDown, HelpCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { type DecisionPriority, getPriorityMeta } from "../decision";
import type { ScoreComponent } from "../types";

interface ScoreBreakdownPopoverProps {
  score: number;
  components: ScoreComponent[];
  riskFlags: string[];
  priority: DecisionPriority;
}

function scoreColors(score: number): string {
  if (score >= 75) {
    return "border-[var(--badge-green-border)] bg-[var(--badge-green-bg)] text-[var(--c-green)]";
  }
  if (score >= 50) {
    return "border-[var(--badge-amber-border)] bg-[var(--badge-amber-bg)] text-[var(--c-amber)]";
  }
  return "border-[var(--card-border)] bg-[var(--surface)] text-[var(--text-muted)]";
}

export function ScoreBreakdownPopover({
  score,
  components,
  riskFlags,
  priority,
}: ScoreBreakdownPopoverProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const priorityMeta = getPriorityMeta(priority);

  return (
    <div className="relative" ref={rootRef}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        title="Нажмите, чтобы увидеть, из каких критериев сложился балл"
        className={`flex flex-col items-center rounded-xl border px-2.5 py-1.5 transition hover:brightness-95 ${scoreColors(score)}`}
      >
        <div className="flex items-baseline gap-1">
          <span className="mono-nums text-base leading-tight font-bold">{score}</span>
          <span className="text-[10px] opacity-80">/100</span>
        </div>
        <span className="mt-0.5 inline-flex items-center gap-0.5 text-[10px] font-semibold opacity-90">
          <HelpCircle className="h-2.5 w-2.5" />
          <span>Разбор</span>
          <ChevronDown className={`h-2.5 w-2.5 transition ${open ? "rotate-180" : ""}`} />
        </span>
      </button>

      {open ? (
        <div
          role="dialog"
          aria-label="Разбор оценки поставщика"
          className="absolute right-0 top-full z-30 mt-2 w-72 rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)] p-3.5 text-xs shadow-[0_14px_34px_var(--shadow)] sm:w-80"
        >
          <div className="flex items-center justify-between gap-2 border-b border-[var(--card-border)] pb-2">
            <div>
              <div className="font-bold text-[var(--text)]">Почему {score} из 100</div>
              <div className="text-[11px] text-[var(--text-muted)]">
                Режим: {priorityMeta.label}
              </div>
            </div>
            <span className={`mono-nums rounded-md border px-2 py-0.5 text-xs font-bold ${scoreColors(score)}`}>
              {score}/100
            </span>
          </div>

          <div className="mt-2.5 space-y-2.5">
            {components.map((comp) => {
              const pct = comp.max_points > 0 ? Math.round((comp.points / comp.max_points) * 100) : 0;
              return (
                <div key={comp.key}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[var(--text)]">{comp.label}</span>
                    <span className="mono-nums font-bold text-[var(--text)]">
                      {comp.points} / {comp.max_points}
                    </span>
                  </div>
                  <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface)]">
                    <div
                      className="h-full rounded-full transition-all"
                      style={{
                        width: `${pct}%`,
                        backgroundColor:
                          pct >= 75 ? "var(--c-green)" : pct >= 40 ? "var(--primary)" : "var(--c-amber)",
                      }}
                    />
                  </div>
                  <p className="mt-0.5 text-[11px] leading-snug text-[var(--text-muted)]">
                    {comp.reason}
                  </p>
                </div>
              );
            })}
          </div>

          {riskFlags.length > 0 ? (
            <div className="mt-2.5 space-y-1 rounded-lg border border-[var(--badge-amber-border)] bg-[var(--badge-amber-bg)] p-2">
              {riskFlags.map((flag) => (
                <div key={flag} className="flex items-start gap-1.5 text-[11px] text-[var(--c-amber)]">
                  <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                  <span>{flag}</span>
                </div>
              ))}
            </div>
          ) : null}

          <div className="mt-2.5 border-t border-[var(--card-border)] pt-2 text-[10px] text-[var(--text-dim)]">
            Баллы считаются кодом по подтверждённым фактам с сайта, карт, ЕГРЮЛ и Telegram.
          </div>
        </div>
      ) : null}
    </div>
  );
}
