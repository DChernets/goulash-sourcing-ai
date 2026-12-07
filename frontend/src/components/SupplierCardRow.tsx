import {
  AlertTriangle,
  Building2,
  ExternalLink,
  FileCheck2,
  Mail,
  MapPin,
  MessageSquare,
  Phone,
  Send,
  Star,
  StickyNote,
  Truck,
} from "lucide-react";
import type { DecisionPriority } from "../decision";
import type { ScoreComponent, SupplierCard, SupplierStatus } from "../types";
import {
  DADATA_STATUS_LABELS,
  STATUS_LABELS,
  STATUS_STYLES,
  SUPPLIER_TYPE_LABELS,
  formatAgeYears,
  messengerLabel,
  telHref,
} from "../utils";
import { ScoreBreakdownPopover } from "./ScoreBreakdownPopover";

interface SupplierCardRowProps {
  supplier: SupplierCard;
  displayScore: number;
  displayComponents: ScoreComponent[];
  priority: DecisionPriority;
  rankIndex?: number | null;
  selectedForCompare: boolean;
  compareDisabled: boolean;
  onToggleCompare: (id: string) => void;
  onOpenDetails: (supplier: SupplierCard) => void;
  onOpenRfq: (supplier: SupplierCard) => void;
  onChangeStatus: (id: string, status: SupplierStatus) => void;
}

function sourceBadgeStyle(sourceType: SupplierCard["source_type"]): string {
  if (sourceType === "sensor") {
    return "border-[var(--badge-cyan-border)] bg-[var(--badge-cyan-bg)] text-[var(--c-cyan)]";
  }
  if (sourceType === "maps" || sourceType === "twogis") {
    return "border-[var(--badge-amber-border)] bg-[var(--badge-amber-bg)] text-[var(--c-amber)]";
  }
  if (sourceType === "b2b") {
    return "border-[var(--primary-border)] bg-[var(--primary-soft)] text-[var(--c-link)]";
  }
  return "border-[var(--badge-sky-border)] bg-[var(--badge-sky-bg)] text-[var(--c-sky)]";
}

export function SupplierCardRow({
  supplier,
  displayScore,
  displayComponents,
  priority,
  rankIndex,
  selectedForCompare,
  compareDisabled,
  onToggleCompare,
  onOpenDetails,
  onOpenRfq,
  onChangeStatus,
}: SupplierCardRowProps) {
  const dd = supplier.dadata;
  const isRiskyEntity =
    dd && (dd.status === "LIQUIDATING" || dd.status === "LIQUIDATED" || dd.status === "BANKRUPT");
  const verifiedQuotesCount = supplier.evidence_quotes.filter((q) => q.verified).length;

  return (
    <article
      className={`rounded-xl border bg-[var(--card-bg)] p-4 transition ${
        selectedForCompare
          ? "border-[var(--primary)] ring-2 ring-[var(--primary-soft)]"
          : "border-[var(--card-border)] hover:border-[var(--border-strong)]"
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
            <div className="flex flex-wrap items-center gap-2">
              {rankIndex === 0 ? (
                <span className="rounded-md bg-[var(--primary)] px-2 py-0.5 text-[11px] font-bold text-white">
                  #1 Лидер
                </span>
              ) : rankIndex === 1 ? (
                <span className="rounded-md border border-[var(--primary-border)] bg-[var(--primary-soft)] px-2 py-0.5 text-[11px] font-semibold text-[var(--c-link)]">
                  #2 Запасной
                </span>
              ) : null}

              <button
                type="button"
                onClick={() => onOpenDetails(supplier)}
                className="text-left text-base font-bold text-[var(--text)] hover:text-[var(--c-link)]"
              >
                {supplier.company_name}
              </button>

              <span className="rounded-md border border-[var(--card-border)] bg-[var(--surface)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-muted)]">
                {SUPPLIER_TYPE_LABELS[supplier.supplier_type]}
              </span>

              <span
                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${sourceBadgeStyle(
                  supplier.source_type,
                )}`}
              >
                {supplier.source_label}
              </span>

              {supplier.rating ? (
                <span className="inline-flex items-center gap-1 rounded-md border border-[var(--badge-amber-border)] bg-[var(--badge-amber-bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--c-amber)]">
                  <Star className="h-3 w-3 fill-current" />
                  <span className="mono-nums">
                    {supplier.rating.toFixed(1)}
                    {supplier.reviews_count ? ` (${supplier.reviews_count})` : ""}
                  </span>
                </span>
              ) : null}

              {dd ? (
                <span
                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                    isRiskyEntity
                      ? "border-[var(--badge-red-border)] bg-[var(--badge-red-bg)] text-[var(--c-red)]"
                      : "border-[var(--badge-green-border)] bg-[var(--badge-green-bg)] text-[var(--c-green)]"
                  }`}
                >
                  <Building2 className="h-3 w-3" />
                  <span>
                    ЕГРЮЛ · {DADATA_STATUS_LABELS[dd.status || ""] || dd.status || "Проверено"}
                    {dd.age_years !== null ? ` · ${formatAgeYears(dd.age_years)}` : ""}
                  </span>
                </span>
              ) : (
                <span className="rounded-md border border-[var(--card-border)] bg-[var(--surface)] px-2 py-0.5 text-[11px] text-[var(--text-dim)]">
                  ИНН не найден
                </span>
              )}

              {supplier.is_stale ? (
                <span className="rounded-md border border-[var(--badge-amber-border)] bg-[var(--badge-amber-bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--c-amber)]">
                  Обновить (&gt;7 дн.)
                </span>
              ) : null}
            </div>

            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[var(--text-muted)]">
              <a
                href={supplier.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 font-medium text-[var(--c-link)] hover:underline"
              >
                <span>{supplier.domain}</span>
                <ExternalLink className="h-3 w-3" />
              </a>
              {supplier.maps_url && supplier.maps_url !== supplier.source_url ? (
                <a
                  href={supplier.maps_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 font-medium text-[var(--c-amber)] hover:underline"
                >
                  <MapPin className="h-3 w-3" />
                  <span>На карте</span>
                </a>
              ) : null}
              {supplier.legal_name ? <span>{supplier.legal_name}</span> : null}
              {supplier.inn ? <span className="mono-nums">ИНН {supplier.inn}</span> : null}
              {verifiedQuotesCount > 0 ? (
                <span className="text-[var(--c-green)]">
                  Цитаты: {verifiedQuotesCount}/{supplier.evidence_quotes.length}
                </span>
              ) : null}
            </div>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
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
          {supplier.product_assortment_summary}
        </p>
      ) : null}

      <div className="mt-3 grid grid-cols-1 gap-3 border-t border-[var(--card-border)] pt-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
        <div className="space-y-1">
          <div className="font-semibold text-[var(--text-muted)]">Контакты</div>
          {supplier.phones.length > 0 ? (
            <div className="flex items-center gap-1.5 text-[var(--text)]">
              <Phone className="h-3.5 w-3.5 shrink-0 text-[var(--text-dim)]" />
              <a href={telHref(supplier.phones[0])} className="truncate hover:text-[var(--c-link)]">
                {supplier.phones[0]}
              </a>
              {supplier.phones.length > 1 ? (
                <span className="text-[11px] text-[var(--text-dim)]">
                  +{supplier.phones.length - 1}
                </span>
              ) : null}
            </div>
          ) : null}
          {supplier.emails.length > 0 ? (
            <div className="flex items-center gap-1.5 text-[var(--text)]">
              <Mail className="h-3.5 w-3.5 shrink-0 text-[var(--text-dim)]" />
              <a
                href={`mailto:${supplier.emails[0]}`}
                className="truncate hover:text-[var(--c-link)]"
              >
                {supplier.emails[0]}
              </a>
            </div>
          ) : null}
          {supplier.messengers.length > 0 ? (
            <div className="flex items-center gap-1.5 text-[var(--text)]">
              <MessageSquare className="h-3.5 w-3.5 shrink-0 text-[var(--text-dim)]" />
              <a
                href={supplier.messengers[0]}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 truncate font-medium text-[var(--c-link)] hover:underline"
              >
                <span className="truncate">{messengerLabel(supplier.messengers[0])}</span>
                <ExternalLink className="h-2.5 w-2.5 shrink-0" />
              </a>
            </div>
          ) : null}
          {supplier.phones.length === 0 &&
          supplier.emails.length === 0 &&
          supplier.messengers.length === 0 ? (
            <span className="text-[var(--text-dim)]">Не найдены на сайте</span>
          ) : null}
        </div>

        <div className="space-y-1">
          <div className="font-semibold text-[var(--text-muted)]">Цена и мин. заказ (MOQ)</div>
          <div>
            <span className="text-[var(--text-dim)]">Цена: </span>
            {supplier.price_info ? (
              <span className="font-semibold text-[var(--text)]">{supplier.price_info}</span>
            ) : (
              <span className="text-[var(--text-dim)]">по запросу</span>
            )}
          </div>
          <div>
            <span className="text-[var(--text-dim)]">MOQ: </span>
            {supplier.min_order ? (
              <span className="font-semibold text-[var(--text)]">{supplier.min_order}</span>
            ) : (
              <span className="text-[var(--text-dim)]">не указан</span>
            )}
          </div>
        </div>

        <div className="space-y-1">
          <div className="flex items-center gap-1 font-semibold text-[var(--text-muted)]">
            <Truck className="h-3.5 w-3.5 text-[var(--text-dim)]" />
            <span>Доставка и география</span>
          </div>
          <div className="text-[var(--text)]">
            {supplier.city_or_regions.length > 0
              ? supplier.city_or_regions.slice(0, 4).join(", ")
              : "Регион не указан"}
          </div>
          <div className="line-clamp-2 text-[var(--text-muted)]">
            {supplier.delivery_terms || supplier.address || (
              <span className="text-[var(--text-dim)]">Условия доставки не указаны</span>
            )}
          </div>
        </div>

        <div className="space-y-1">
          <div className="flex items-center gap-1 font-semibold text-[var(--text-muted)]">
            <FileCheck2 className="h-3.5 w-3.5 text-[var(--text-dim)]" />
            <span>Документы и риски</span>
          </div>
          {supplier.certificates_and_compliance.length > 0 ? (
            <div className="flex flex-wrap gap-1">
              {supplier.certificates_and_compliance.slice(0, 4).map((cert) => (
                <span
                  key={cert}
                  className="rounded border border-[var(--card-border)] bg-[var(--surface)] px-1.5 py-0.5 text-[11px] text-[var(--text)]"
                >
                  {cert}
                </span>
              ))}
            </div>
          ) : (
            <div className="text-[var(--text-dim)]">Сертификаты не указаны</div>
          )}
          {supplier.score_breakdown.risk_flags.length > 0 ? (
            <div className="flex items-start gap-1 text-[11px] text-[var(--c-amber)]">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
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
            className={`rounded-lg border px-2.5 py-1 text-xs font-semibold focus:outline-none ${STATUS_STYLES[supplier.status]}`}
          >
            {(Object.keys(STATUS_LABELS) as SupplierStatus[]).map((st) => (
              <option key={st} value={st}>
                {STATUS_LABELS[st]}
              </option>
            ))}
          </select>

          {supplier.notes ? (
            <span className="inline-flex max-w-xs items-center gap-1 truncate rounded-md border border-[var(--badge-amber-border)] bg-[var(--badge-amber-bg)] px-2 py-1 text-[11px] text-[var(--c-amber)]">
              <StickyNote className="h-3 w-3 shrink-0" />
              <span className="truncate">{supplier.notes}</span>
            </span>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onOpenDetails(supplier)}
            className="rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-semibold text-[var(--text)] transition hover:bg-[var(--surface-hover)]"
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
