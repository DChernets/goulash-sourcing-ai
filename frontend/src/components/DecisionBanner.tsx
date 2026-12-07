import { Check, ExternalLink, Scale, Send } from "lucide-react";
import type { DecisionRecommendation } from "../decision";
import type { SupplierCard } from "../types";
import {
  SUPPLIER_TYPE_LABELS,
  formatAgeYears,
  getMessengerHref,
  getTelegramContactInfo,
  isWhatsAppUrl,
  messengerLabel,
  sortMessengersByReachability,
  telHref,
} from "../utils";
import { EmailActionLink } from "./EmailActionLink";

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

  const sortedMessengers = sortMessengersByReachability(
    leader.messengers,
    leader.telegram_contacts,
  );
  const directMessengers = sortedMessengers
    .filter((m) => {
      if (isWhatsAppUrl(m)) return true;
      const tg = getTelegramContactInfo(m, leader.telegram_contacts);
      return Boolean(tg && tg.canDm);
    })
    .slice(0, 2);
  const fallbackChannel =
    directMessengers.length === 0 && sortedMessengers[0] ? sortedMessengers[0] : null;
  const hasAnyContact =
    directMessengers.length > 0 ||
    fallbackChannel !== null ||
    leader.phones.length > 0 ||
    leader.emails.length > 0;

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
            {hasAnyContact ? (
              <li className="flex items-start gap-2">
                <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--c-green)]" />
                <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5">
                  <span>Связь:</span>
                  {directMessengers.map((m) => (
                    <a
                      key={m}
                      href={getMessengerHref(m, leader.telegram_contacts)}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-[var(--c-link)] hover:underline"
                    >
                      <span>{messengerLabel(m, leader.telegram_contacts)}</span>
                      <ExternalLink className="h-2.5 w-2.5" />
                    </a>
                  ))}
                  {leader.phones[0] ? (
                    <a
                      href={telHref(leader.phones[0])}
                      className="font-medium text-[var(--text)] hover:text-[var(--c-link)] hover:underline"
                    >
                      {leader.phones[0]}
                    </a>
                  ) : null}
                  {leader.emails[0] ? <EmailActionLink email={leader.emails[0]} /> : null}
                  {fallbackChannel ? (
                    <a
                      href={getMessengerHref(fallbackChannel, leader.telegram_contacts)}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[var(--text-muted)] hover:underline"
                    >
                      <span>{messengerLabel(fallbackChannel, leader.telegram_contacts)}</span>
                      <ExternalLink className="h-2.5 w-2.5" />
                    </a>
                  ) : null}
                </div>
              </li>
            ) : null}
            {leader.reputation && leader.reputation.sentiment !== "not_found" ? (
              <li className="flex items-start gap-2">
                <Check
                  className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${
                    leader.reputation.sentiment === "negative"
                      ? "text-[var(--c-red)]"
                      : leader.reputation.sentiment === "mixed"
                        ? "text-[var(--c-amber)]"
                        : "text-[var(--c-green)]"
                  }`}
                />
                <span className="line-clamp-1">
                  Отзывы:{" "}
                  {leader.reputation.rating_estimate
                    ? `${leader.reputation.rating_estimate.toFixed(1)}★ · `
                    : ""}
                  {leader.reputation.summary}
                </span>
              </li>
            ) : null}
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
