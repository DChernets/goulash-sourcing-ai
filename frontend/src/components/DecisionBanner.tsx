import { Check, Scale, Send } from "lucide-react";
import type { DecisionRecommendation } from "../decision";
import type { SupplierCard } from "../types";
import { SUPPLIER_TYPE_LABELS, formatAgeYears } from "../utils";

interface DecisionBannerProps {
  recommendation: DecisionRecommendation;
  hasActivePrefs: boolean;
  onOpenRfq: (supplier: SupplierCard) => void;
  onOpenDetails: (supplier: SupplierCard) => void;
  onCompareTop3: () => void;
}

export function DecisionBanner({
  recommendation,
  hasActivePrefs,
  onOpenRfq,
  onOpenDetails,
  onCompareTop3,
}: DecisionBannerProps) {
  const primary = recommendation.primary;
  const backup = recommendation.backup;

  if (!primary) return null;

  const leader = primary.item.supplier;
  const leaderScore = primary.item.score;

  const metaParts: string[] = [SUPPLIER_TYPE_LABELS[leader.supplier_type]];
  if (leader.dadata?.status === "ACTIVE") {
    const age =
      leader.dadata.age_years !== null ? ` (${formatAgeYears(leader.dadata.age_years)})` : "";
    metaParts.push(`ЕГРЮЛ${age}`);
  }
  if (leader.rating) {
    metaParts.push(`★ ${leader.rating.toFixed(1)}`);
  }

  return (
    <section className="surface-card rounded-xl border-l-[3px] border-l-[var(--primary)] px-4 py-3.5 sm:px-5">
      <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
        <div className="min-w-0 flex-1 space-y-2">
          <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
            <span className="text-[11px] font-bold tracking-wide text-[var(--c-link)] uppercase">
              Написать первым
            </span>
            <button
              type="button"
              onClick={() => onOpenDetails(leader)}
              className="text-left text-base font-bold text-[var(--text)] hover:text-[var(--c-link)]"
            >
              #1 {leader.company_name}
            </button>
            <span className="mono-nums text-xs font-bold text-[var(--c-green)]">
              {leaderScore}/100
            </span>
            <span className="text-xs text-[var(--text-muted)]">· {metaParts.join(" · ")}</span>
            {hasActivePrefs && recommendation.matchedCount === 0 ? (
              <span className="text-[11px] text-[var(--c-amber)]">
                (нет точного совпадения по фильтру - показан лучший доступный)
              </span>
            ) : null}
          </div>

          <ul className="space-y-1 text-xs text-[var(--text)]">
            {primary.reasons.map((r) => (
              <li key={r} className="flex items-start gap-2">
                <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--c-green)]" />
                <span>{r}</span>
              </li>
            ))}
          </ul>

          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[var(--text-muted)]">
            <span>{primary.verifyNext}</span>
            {backup ? (
              <>
                <span className="text-[var(--text-dim)]">·</span>
                <span>
                  Запасной:{" "}
                  <button
                    type="button"
                    onClick={() => onOpenDetails(backup.item.supplier)}
                    className="font-semibold text-[var(--c-link)] hover:underline"
                  >
                    #2 {backup.item.supplier.company_name}
                  </button>{" "}
                  <span className="mono-nums">({backup.item.score})</span>
                </span>
              </>
            ) : null}
          </div>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onOpenRfq(leader)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-[var(--primary-hover)]"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Запросить КП</span>
          </button>

          {recommendation.totalCount >= 2 ? (
            <button
              type="button"
              onClick={onCompareTop3}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-3 py-2 text-xs font-medium text-[var(--text)] transition hover:bg-[var(--surface-hover)]"
            >
              <Scale className="h-3.5 w-3.5 text-[var(--text-muted)]" />
              <span>Сравнить Топ-3</span>
            </button>
          ) : null}
        </div>
      </div>
    </section>
  );
}
