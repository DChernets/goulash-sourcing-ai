import {
  AlertTriangle,
  ExternalLink,
  Loader2,
  Mail,
  MapPin,
  MessageSquare,
  Phone,
  SearchCheck,
  Send,
  StickyNote,
} from "lucide-react";
import type { DecisionPriority } from "../decision";
import type { ScoreComponent, SupplierCard, SupplierStatus } from "../types";
import {
  DADATA_STATUS_LABELS,
  STATUS_LABELS,
  STATUS_STYLES,
  SUPPLIER_TYPE_LABELS,
  cleanRepeatedWords,
  formatAgeYears,
  formatDisplayDomain,
  getMessengerHref,
  getTelegramContactInfo,
  messengerLabel,
  sortMessengersByReachability,
  telHref,
} from "../utils";
import { EmailActionLink } from "./EmailActionLink";
import { ScoreBreakdownPopover } from "./ScoreBreakdownPopover";

interface SupplierCardRowProps {
  supplier: SupplierCard;
  displayScore: number;
  displayComponents: ScoreComponent[];
  priority: DecisionPriority;
  rankIndex?: number | null;
  targetCity?: string;
  selectedForCompare: boolean;
  compareDisabled: boolean;
  checkingReviews?: boolean;
  onToggleCompare: (id: string) => void;
  onOpenDetails: (supplier: SupplierCard) => void;
  onOpenRfq: (supplier: SupplierCard) => void;
  onChangeStatus: (id: string, status: SupplierStatus) => void;
  onCheckReviews: (id: string) => void;
}

export function SupplierCardRow({
  supplier,
  displayScore,
  displayComponents,
  priority,
  rankIndex,
  targetCity,
  selectedForCompare,
  compareDisabled,
  checkingReviews = false,
  onToggleCompare,
  onOpenDetails,
  onOpenRfq,
  onChangeStatus,
  onCheckReviews,
}: SupplierCardRowProps) {
  const dd = supplier.dadata;
  const isRiskyEntity =
    dd && (dd.status === "LIQUIDATING" || dd.status === "LIQUIDATED" || dd.status === "BANKRUPT");
  const verifiedQuotesCount = supplier.evidence_quotes.filter((q) => q.verified).length;
  const regionMatch = supplier.score_breakdown.region_match ?? "unknown";
  const originCity =
    dd?.address?.match(/г\.?\s+([^,]+)/)?.[1]?.trim() || supplier.city_or_regions[0] || "";
  const isOtherRegion =
    regionMatch !== "local" &&
    Boolean(originCity) &&
    originCity.toLowerCase() !== (targetCity || "").toLowerCase();
  const sortedMessengers = sortMessengersByReachability(
    supplier.messengers,
    supplier.telegram_contacts,
  );
  const directOrTopMessengers = sortedMessengers.slice(0, 3);

  return (
    <article
      className={`surface-card rounded-xl p-4 transition ${
        selectedForCompare ? "ring-2 ring-[var(--primary)]" : ""
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <input
            type="checkbox"
            checked={selectedForCompare}
            disabled={!selectedForCompare && compareDisabled}
            onChange={() => onToggleCompare(supplier.id)}
            aria-label={`Выбрать ${supplier.company_name} для сравнения`}
            className="mt-1 h-4 w-4 shrink-0 cursor-pointer rounded accent-[var(--primary)]"
          />

          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
              {rankIndex === 0 ? (
                <span className="mono-nums rounded bg-[var(--primary-soft)] px-1.5 py-0.5 text-[11px] font-bold text-[var(--c-link)]">
                  #1
                </span>
              ) : rankIndex === 1 ? (
                <span className="mono-nums rounded bg-[var(--surface)] px-1.5 py-0.5 text-[11px] font-semibold text-[var(--text-muted)]">
                  #2
                </span>
              ) : null}

              <button
                type="button"
                onClick={() => onOpenDetails(supplier)}
                className="text-left text-[15px] font-semibold text-[var(--text)] hover:text-[var(--c-link)]"
              >
                {supplier.company_name}
              </button>

              <span className="text-xs text-[var(--text-muted)]">
                {SUPPLIER_TYPE_LABELS[supplier.supplier_type]}
              </span>

              {isOtherRegion ? (
                <span className="inline-flex items-center rounded-full bg-[var(--c-amber)]/10 px-2 py-0.5 text-[11px] font-medium text-[var(--c-amber)]">
                  Другой регион{originCity ? `: ${originCity}` : ""}
                </span>
              ) : null}

              {dd ? (
                <span
                  className={`inline-flex items-center gap-1.5 text-xs font-medium ${
                    isRiskyEntity ? "text-[var(--c-red)]" : "text-[var(--c-green)]"
                  }`}
                >
                  <span className="text-[var(--text-dim)]">·</span>
                  <span
                    className={`inline-block h-1.5 w-1.5 rounded-full ${
                      isRiskyEntity ? "bg-[var(--c-red)]" : "bg-[var(--c-green)]"
                    }`}
                  />
                  <span>
                    ЕГРЮЛ {DADATA_STATUS_LABELS[dd.status || ""] || dd.status || "Действует"}
                    {dd.age_years !== null ? ` · ${formatAgeYears(dd.age_years)}` : ""}
                  </span>
                </span>
              ) : null}

              {supplier.rating ? (
                <span className="mono-nums text-xs text-[var(--c-amber)]">
                  <span className="mr-1 text-[var(--text-dim)]">·</span>★{" "}
                  {supplier.rating.toFixed(1)}
                  {supplier.reviews_count ? ` (${supplier.reviews_count})` : ""}
                </span>
              ) : null}

              <span className="text-xs text-[var(--text-dim)]">· {supplier.source_label}</span>

              {supplier.is_stale ? (
                <span className="text-[11px] text-[var(--c-amber)]">· Обновить (&gt;7 дн.)</span>
              ) : null}
            </div>

            <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-[var(--text-muted)]">
              <a
                href={supplier.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 font-medium text-[var(--c-link)] hover:underline"
              >
                <span>{formatDisplayDomain(supplier.domain)}</span>
                <ExternalLink className="h-3 w-3" />
              </a>
              {supplier.maps_url && supplier.maps_url !== supplier.source_url ? (
                <a
                  href={supplier.maps_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-[var(--text-muted)] hover:text-[var(--c-link)] hover:underline"
                >
                  <MapPin className="h-3 w-3" />
                  <span>На карте</span>
                </a>
              ) : null}
              {supplier.legal_name ? <span>{supplier.legal_name}</span> : null}
              {supplier.inn ? <span className="mono-nums">ИНН {supplier.inn}</span> : null}
              {verifiedQuotesCount > 0 ? (
                <span className="text-[var(--c-green)]">
                  цитаты {verifiedQuotesCount}/{supplier.evidence_quotes.length}
                </span>
              ) : null}
            </div>
          </div>
        </div>

        <div className="shrink-0">
          <ScoreBreakdownPopover
            score={displayScore}
            components={displayComponents}
            riskFlags={supplier.score_breakdown.risk_flags}
            priority={priority}
          />
        </div>
      </div>

      {supplier.product_assortment_summary ? (
        <p className="mt-2.5 text-xs leading-relaxed text-[var(--text-muted)]">
          {cleanRepeatedWords(supplier.product_assortment_summary)}
        </p>
      ) : null}

      <div className="mt-3 grid grid-cols-1 gap-3 border-t border-[var(--card-border)] pt-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
        <div className="space-y-1">
          <div className="font-medium text-[var(--text-dim)]">Контакты</div>
          {supplier.phones.length > 0 ? (
            <div className="flex items-center gap-1.5 text-[var(--text)]">
              <Phone className="h-3.5 w-3.5 shrink-0 text-[var(--text-dim)]" />
              <a href={telHref(supplier.phones[0])} className="truncate hover:text-[var(--c-link)]">
                {supplier.phones[0]}
              </a>
              {supplier.phones.length > 1 ? (
                <button
                  type="button"
                  onClick={() => onOpenDetails(supplier)}
                  className="text-[11px] font-medium text-[var(--text-dim)] hover:text-[var(--c-link)] hover:underline"
                  title="Показать все телефоны"
                >
                  +{supplier.phones.length - 1}
                </button>
              ) : null}
            </div>
          ) : null}
          {supplier.emails.length > 0 ? (
            <div className="flex items-center gap-1.5 text-[var(--text)]">
              <Mail className="h-3.5 w-3.5 shrink-0 text-[var(--text-dim)]" />
              <EmailActionLink email={supplier.emails[0]} className="min-w-0 flex-1" />
              {supplier.emails.length > 1 ? (
                <button
                  type="button"
                  onClick={() => onOpenDetails(supplier)}
                  className="text-[11px] font-medium text-[var(--text-dim)] hover:text-[var(--c-link)] hover:underline"
                  title="Показать все email"
                >
                  +{supplier.emails.length - 1}
                </button>
              ) : null}
            </div>
          ) : null}
          {directOrTopMessengers.map((m) => {
            const tg = getTelegramContactInfo(m, supplier.telegram_contacts);
            const isReadOnlyChannel = Boolean(tg && !tg.canDm);
            return (
              <div key={m} className="flex items-center gap-1.5">
                <MessageSquare className="h-3.5 w-3.5 shrink-0 text-[var(--text-dim)]" />
                <a
                  href={getMessengerHref(m, supplier.telegram_contacts)}
                  target="_blank"
                  rel="noreferrer"
                  title={tg?.title || undefined}
                  className={`inline-flex items-center gap-1 truncate hover:underline ${
                    isReadOnlyChannel
                      ? "text-[var(--text-muted)]"
                      : "font-medium text-[var(--c-link)]"
                  }`}
                >
                  <span className="truncate">
                    {messengerLabel(m, supplier.telegram_contacts)}
                  </span>
                  <ExternalLink className="h-2.5 w-2.5 shrink-0" />
                </a>
              </div>
            );
          })}
          {supplier.phones.length === 0 &&
          supplier.emails.length === 0 &&
          supplier.messengers.length === 0 ? (
            <span className="text-[var(--text-dim)]">Не найдены</span>
          ) : null}
        </div>

        <div className="space-y-1">
          <div className="font-medium text-[var(--text-dim)]">Цена и мин. заказ (MOQ)</div>
          <div>
            <span className="text-[var(--text-muted)]">Цена: </span>
            {supplier.price_info ? (
              <span className="font-medium text-[var(--text)]">{supplier.price_info}</span>
            ) : (
              <span className="text-[var(--text-dim)]">по запросу</span>
            )}
          </div>
          <div>
            <span className="text-[var(--text-muted)]">MOQ: </span>
            {supplier.min_order ? (
              <span className="font-medium text-[var(--text)]">{supplier.min_order}</span>
            ) : (
              <span className="text-[var(--text-dim)]">не указан</span>
            )}
          </div>
        </div>

        <div className="space-y-1">
          <div className="font-medium text-[var(--text-dim)]">Доставка и география</div>
          <div className="text-[var(--text)]">
            {supplier.city_or_regions.length > 0
              ? supplier.city_or_regions.slice(0, 4).join(", ")
              : "Регион не указан"}
          </div>
          <div className="line-clamp-2 text-[var(--text-muted)]">
            {supplier.delivery_terms
              ? cleanRepeatedWords(supplier.delivery_terms)
              : supplier.address || (
                  <span className="text-[var(--text-dim)]">Условия не указаны</span>
                )}
          </div>
        </div>

        <div className="space-y-1">
          <div className="font-medium text-[var(--text-dim)]">Документы и риски</div>
          {supplier.certificates_and_compliance.length > 0 ? (
            <div className="text-[var(--text)]">
              {supplier.certificates_and_compliance.slice(0, 4).join(" · ")}
            </div>
          ) : (
            <div className="text-[var(--text-dim)]">Сертификаты не указаны</div>
          )}
          {supplier.reputation ? (
            <button
              type="button"
              onClick={() => onOpenDetails(supplier)}
              className="mt-1 flex items-center gap-1 text-left text-[11px] hover:underline"
            >
              <span
                className={
                  supplier.reputation.sentiment === "positive"
                    ? "font-medium text-[var(--c-green)]"
                    : supplier.reputation.sentiment === "negative"
                      ? "font-medium text-[var(--c-red)]"
                      : supplier.reputation.sentiment === "mixed"
                        ? "font-medium text-[var(--c-amber)]"
                        : "text-[var(--text-dim)]"
                }
              >
                {supplier.reputation.sentiment === "positive"
                  ? `Отзывы: положительные${
                      supplier.reputation.rating_estimate
                        ? ` (${supplier.reputation.rating_estimate.toFixed(1)}★)`
                        : ""
                    }`
                  : supplier.reputation.sentiment === "mixed"
                    ? `Отзывы: смешанные${
                        supplier.reputation.rating_estimate
                          ? ` (${supplier.reputation.rating_estimate.toFixed(1)}★)`
                          : ""
                      }`
                    : supplier.reputation.sentiment === "negative"
                      ? "Отзывы: есть негатив"
                      : "Отзывы: не найдены"}
              </span>
            </button>
          ) : (
            <button
              type="button"
              disabled={checkingReviews}
              onClick={() => onCheckReviews(supplier.id)}
              className="mt-1 inline-flex items-center gap-1 text-[11px] font-medium text-[var(--c-link)] hover:underline disabled:opacity-50"
            >
              {checkingReviews ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <SearchCheck className="h-3 w-3" />
              )}
              <span>{checkingReviews ? "Ищем отзывы..." : "Проверить отзывы"}</span>
            </button>
          )}
          {supplier.score_breakdown.risk_flags.length > 0 ? (
            <div className="flex items-start gap-1 text-[11px] text-[var(--c-amber)]">
              <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
              <span className="line-clamp-2">{supplier.score_breakdown.risk_flags[0]}</span>
            </div>
          ) : null}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--card-border)] pt-3">
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label={`Статус работы с ${supplier.company_name}`}
            value={supplier.status}
            onChange={(e) => onChangeStatus(supplier.id, e.target.value as SupplierStatus)}
            className={`rounded-lg border px-2.5 py-1 text-xs font-medium focus:outline-none ${STATUS_STYLES[supplier.status]}`}
          >
            {(Object.keys(STATUS_LABELS) as SupplierStatus[]).map((st) => (
              <option key={st} value={st}>
                {STATUS_LABELS[st]}
              </option>
            ))}
          </select>

          {supplier.notes ? (
            <span className="inline-flex max-w-xs items-center gap-1 truncate text-[11px] text-[var(--c-amber)]">
              <StickyNote className="h-3 w-3 shrink-0" />
              <span className="truncate">{supplier.notes}</span>
            </span>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onOpenDetails(supplier)}
            className="rounded-lg px-2.5 py-1.5 text-xs font-medium text-[var(--text-muted)] transition hover:bg-[var(--veil)] hover:text-[var(--text)]"
          >
            Подробнее и цитаты
          </button>
          <button
            type="button"
            onClick={() => onOpenRfq(supplier)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-[var(--primary-hover)]"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Запросить КП</span>
          </button>
        </div>
      </div>
    </article>
  );
}
