import {
  Award,
  Building2,
  CheckCircle2,
  ChevronDown,
  Scale,
  Send,
  SlidersHorizontal,
  Star,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  type BuyerPrefs,
  DEFAULT_BUYER_PREFS,
  type DecisionPriority,
  type DecisionRecommendation,
  PRIORITY_OPTIONS,
} from "../decision";
import type { SupplierCard } from "../types";

interface DecisionBannerProps {
  priority: DecisionPriority;
  prefs: BuyerPrefs;
  recommendation: DecisionRecommendation;
  onChangePriority: (priority: DecisionPriority) => void;
  onChangePrefs: (prefs: BuyerPrefs) => void;
  onOpenRfq: (supplier: SupplierCard) => void;
  onOpenDetails: (supplier: SupplierCard) => void;
  onCompareTop3: () => void;
}

export function DecisionBanner({
  priority,
  prefs,
  recommendation,
  onChangePriority,
  onChangePrefs,
  onOpenRfq,
  onOpenDetails,
  onCompareTop3,
}: DecisionBannerProps) {
  const [prefsOpen, setPrefsOpen] = useState(false);
  const prefsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!prefsOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (prefsRef.current && !prefsRef.current.contains(e.target as Node)) {
        setPrefsOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPrefsOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [prefsOpen]);

  const activePrefsCount = Object.values(prefs).filter(Boolean).length;
  const primary = recommendation.primary;
  const backup = recommendation.backup;

  if (!primary) return null;

  const leader = primary.item.supplier;
  const leaderScore = primary.item.score;

  return (
    <section className="rounded-xl border border-[var(--primary-border)] bg-[var(--card-bg)] p-4 shadow-[0_4px_20px_var(--shadow)]">
      {/* Priority bar + collapsible buyer preferences */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--card-border)] pb-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs font-semibold text-[var(--text-muted)]">
            Приоритет выбора:
          </span>
          {PRIORITY_OPTIONS.map((opt) => {
            const active = priority === opt.key;
            return (
              <button
                key={opt.key}
                type="button"
                title={opt.shortDesc}
                onClick={() => onChangePriority(opt.key)}
                className={`rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
                  active
                    ? "border-[var(--primary)] bg-[var(--primary)] text-white shadow-xs"
                    : "border-[var(--card-border)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>

        <div className="relative" ref={prefsRef}>
          <button
            type="button"
            onClick={() => setPrefsOpen((v) => !v)}
            aria-expanded={prefsOpen}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
              activePrefsCount > 0
                ? "border-[var(--primary-border)] bg-[var(--primary-soft)] text-[var(--c-link)]"
                : "border-[var(--card-border)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
            }`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            <span>
              Условия закупщика{activePrefsCount > 0 ? ` (${activePrefsCount})` : ""}
            </span>
            <ChevronDown className={`h-3 w-3 transition ${prefsOpen ? "rotate-180" : ""}`} />
          </button>

          {prefsOpen ? (
            <div className="absolute right-0 top-full z-30 mt-2 w-72 rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)] p-3 text-xs shadow-[0_12px_30px_var(--shadow)]">
              <div className="mb-2 flex items-center justify-between">
                <span className="font-bold text-[var(--text)]">Фильтр рекомендации</span>
                {activePrefsCount > 0 ? (
                  <button
                    type="button"
                    onClick={() => onChangePrefs(DEFAULT_BUYER_PREFS)}
                    className="text-[11px] font-semibold text-[var(--c-link)] hover:underline"
                  >
                    Сбросить
                  </button>
                ) : null}
              </div>
              <div className="space-y-2">
                {(
                  [
                    ["onlyEgrul", "Только с действующим ЕГРЮЛ (DaData)"],
                    ["onlyDirectMessenger", "Только с прямым Telegram / WhatsApp"],
                    ["needDocs", "Нужны документы (Меркурий / ЭДО / ХАССП)"],
                    ["needSmallMoq", "Нужен понятный MOQ / мелкий опт"],
                  ] as [keyof BuyerPrefs, string][]
                ).map(([key, label]) => (
                  <label
                    key={key}
                    className="flex cursor-pointer items-start gap-2 rounded-lg p-1.5 hover:bg-[var(--veil)]"
                  >
                    <input
                      type="checkbox"
                      checked={prefs[key]}
                      onChange={(e) => onChangePrefs({ ...prefs, [key]: e.target.checked })}
                      className="mt-0.5 h-3.5 w-3.5 rounded accent-[var(--primary)]"
                    />
                    <span className="text-[var(--text)]">{label}</span>
                  </label>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      </div>

      {/* Main Decision Verdict */}
      <div className="mt-3 flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
        <div className="min-w-0 flex-1 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded-md border border-[var(--primary-border)] bg-[var(--primary-soft)] px-2 py-0.5 text-[11px] font-bold text-[var(--c-link)]">
              <Award className="h-3.5 w-3.5" />
              <span>Кому написать первым</span>
            </span>

            <button
              type="button"
              onClick={() => onOpenDetails(leader)}
              className="text-left text-base font-bold text-[var(--text)] hover:text-[var(--c-link)]"
            >
              #1 {leader.company_name}
            </button>

            <span className="mono-nums rounded-md border border-[var(--badge-green-border)] bg-[var(--badge-green-bg)] px-2 py-0.5 text-xs font-bold text-[var(--c-green)]">
              {leaderScore} / 100
            </span>

            {leader.dadata?.status === "ACTIVE" ? (
              <span className="inline-flex items-center gap-1 rounded-md border border-[var(--badge-green-border)] bg-[var(--badge-green-bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--c-green)]">
                <Building2 className="h-3 w-3" />
                <span>ЕГРЮЛ</span>
              </span>
            ) : null}

            {leader.rating ? (
              <span className="inline-flex items-center gap-1 rounded-md border border-[var(--badge-amber-border)] bg-[var(--badge-amber-bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--c-amber)]">
                <Star className="h-3 w-3 fill-current" />
                <span className="mono-nums">{leader.rating.toFixed(1)}</span>
              </span>
            ) : null}

            {activePrefsCount > 0 && recommendation.matchedCount === 0 ? (
              <span className="rounded-md border border-[var(--badge-amber-border)] bg-[var(--badge-amber-bg)] px-2 py-0.5 text-[11px] text-[var(--c-amber)]">
                Нет точного совпадения по условиям - показан ближайший лидер
              </span>
            ) : null}
          </div>

          <ul className="grid grid-cols-1 gap-1.5 text-xs text-[var(--text)] sm:grid-cols-2">
            {primary.reasons.map((r) => (
              <li key={r} className="flex items-start gap-1.5">
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--c-green)]" />
                <span>{r}</span>
              </li>
            ))}
          </ul>

          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[var(--text-muted)]">
            <span>{primary.verifyNext}</span>
            {backup ? (
              <span>
                Запасной вариант:{" "}
                <button
                  type="button"
                  onClick={() => onOpenDetails(backup.item.supplier)}
                  className="font-semibold text-[var(--c-link)] hover:underline"
                >
                  #2 {backup.item.supplier.company_name}
                </button>{" "}
                <span className="mono-nums">({backup.item.score}/100)</span>
              </span>
            ) : null}
          </div>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onOpenRfq(leader)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--primary)] px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-[var(--primary-hover)]"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Написать лидеру</span>
          </button>

          {recommendation.totalCount >= 2 ? (
            <button
              type="button"
              onClick={onCompareTop3}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--card-border)] bg-[var(--surface)] px-3.5 py-2 text-xs font-semibold text-[var(--text)] transition hover:bg-[var(--surface-hover)]"
            >
              <Scale className="h-3.5 w-3.5 text-[var(--c-link)]" />
              <span>Сравнить Топ-3 (AI)</span>
            </button>
          ) : null}
        </div>
      </div>
    </section>
  );
}
