import {
  AlertTriangle,
  Building2,
  ExternalLink,
  FileCheck2,
  Mail,
  MessageSquare,
  Phone,
  Send,
  StickyNote,
  Truck,
} from "lucide-react";
import type { SupplierCard, SupplierStatus } from "../types";
import {
  DADATA_STATUS_LABELS,
  STATUS_LABELS,
  STATUS_STYLES,
  SUPPLIER_TYPE_LABELS,
  formatAgeYears,
  messengerLabel,
  telHref,
} from "../utils";

interface SupplierCardRowProps {
  supplier: SupplierCard;
  selectedForCompare: boolean;
  compareDisabled: boolean;
  onToggleCompare: (id: string) => void;
  onOpenDetails: (supplier: SupplierCard) => void;
  onOpenRfq: (supplier: SupplierCard) => void;
  onChangeStatus: (id: string, status: SupplierStatus) => void;
}

function scoreColor(score: number): string {
  if (score >= 75) return "border-emerald-200 bg-emerald-50 text-emerald-800";
  if (score >= 50) return "border-amber-200 bg-amber-50 text-amber-800";
  return "border-slate-200 bg-slate-100 text-slate-700";
}

export function SupplierCardRow({
  supplier,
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
      className={`rounded-xl border bg-white p-4 transition ${
        selectedForCompare
          ? "border-teal-500 ring-2 ring-teal-500/15"
          : "border-slate-200 hover:border-slate-300"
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
            className="mt-1 h-4 w-4 shrink-0 cursor-pointer rounded border-slate-300 text-teal-600 focus:ring-teal-600"
          />

          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => onOpenDetails(supplier)}
                className="text-left text-base font-semibold text-slate-900 hover:text-teal-700"
              >
                {supplier.company_name}
              </button>

              <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                {SUPPLIER_TYPE_LABELS[supplier.supplier_type]}
              </span>

              <span
                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                  supplier.source_type === "sensor"
                    ? "border-cyan-200 bg-cyan-50 text-cyan-800"
                    : "border-sky-200 bg-sky-50 text-sky-700"
                }`}
              >
                {supplier.source_label}
              </span>

              {dd ? (
                <span
                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                    isRiskyEntity
                      ? "border-rose-200 bg-rose-50 text-rose-700"
                      : "border-emerald-200 bg-emerald-50 text-emerald-700"
                  }`}
                >
                  <Building2 className="h-3 w-3" />
                  <span>
                    ЕГРЮЛ · {DADATA_STATUS_LABELS[dd.status || ""] || dd.status || "Проверено"}
                    {dd.age_years !== null ? ` · ${formatAgeYears(dd.age_years)}` : ""}
                  </span>
                </span>
              ) : (
                <span className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-500">
                  ИНН не найден
                </span>
              )}

              {supplier.is_stale ? (
                <span className="rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700">
                  Обновить (&gt;7 дн.)
                </span>
              ) : null}
            </div>

            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
              <a
                href={supplier.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 font-medium text-teal-700 hover:underline"
              >
                <span>{supplier.domain}</span>
                <ExternalLink className="h-3 w-3" />
              </a>
              {supplier.legal_name ? <span>{supplier.legal_name}</span> : null}
              {supplier.inn ? <span className="tabular-nums">ИНН {supplier.inn}</span> : null}
              {verifiedQuotesCount > 0 ? (
                <span className="text-emerald-700">
                  Цитаты подтверждены: {verifiedQuotesCount}/{supplier.evidence_quotes.length}
                </span>
              ) : null}
            </div>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <div
            className={`flex flex-col items-center rounded-lg border px-2.5 py-1 ${scoreColor(supplier.score)}`}
            title="Детерминированная оценка полноты и надёжности (0-100)"
          >
            <span className="text-base leading-tight font-bold tabular-nums">{supplier.score}</span>
            <span className="text-[10px] leading-none opacity-80">из 100</span>
          </div>
        </div>
      </div>

      {supplier.product_assortment_summary ? (
        <p className="mt-2.5 text-xs leading-relaxed text-slate-600">
          {supplier.product_assortment_summary}
        </p>
      ) : null}

      <div className="mt-3 grid grid-cols-1 gap-3 border-t border-slate-100 pt-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
        <div className="space-y-1">
          <div className="font-medium text-slate-500">Контакты</div>
          {supplier.phones.length > 0 ? (
            <div className="flex items-center gap-1.5 text-slate-800">
              <Phone className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              <a href={telHref(supplier.phones[0])} className="truncate hover:text-teal-700">
                {supplier.phones[0]}
              </a>
              {supplier.phones.length > 1 ? (
                <span className="text-[11px] text-slate-400">+{supplier.phones.length - 1}</span>
              ) : null}
            </div>
          ) : null}
          {supplier.emails.length > 0 ? (
            <div className="flex items-center gap-1.5 text-slate-700">
              <Mail className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              <a href={`mailto:${supplier.emails[0]}`} className="truncate hover:text-teal-700">
                {supplier.emails[0]}
              </a>
            </div>
          ) : null}
          {supplier.messengers.length > 0 ? (
            <div className="flex items-center gap-1.5 text-slate-700">
              <MessageSquare className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              <a
                href={supplier.messengers[0]}
                target="_blank"
                rel="noreferrer"
                className="truncate text-teal-700 hover:underline"
              >
                {messengerLabel(supplier.messengers[0])}
              </a>
            </div>
          ) : null}
          {supplier.phones.length === 0 &&
          supplier.emails.length === 0 &&
          supplier.messengers.length === 0 ? (
            <span className="text-slate-400">Не найдены на сайте</span>
          ) : null}
        </div>

        <div className="space-y-1">
          <div className="font-medium text-slate-500">Цена и мин. заказ (MOQ)</div>
          <div>
            <span className="text-slate-500">Цена: </span>
            {supplier.price_info ? (
              <span className="font-medium text-slate-900">{supplier.price_info}</span>
            ) : (
              <span className="text-slate-400">по запросу / не указана</span>
            )}
          </div>
          <div>
            <span className="text-slate-500">MOQ: </span>
            {supplier.min_order ? (
              <span className="font-medium text-slate-900">{supplier.min_order}</span>
            ) : (
              <span className="text-slate-400">не указан</span>
            )}
          </div>
        </div>

        <div className="space-y-1">
          <div className="flex items-center gap-1 font-medium text-slate-500">
            <Truck className="h-3.5 w-3.5 text-slate-400" />
            <span>Доставка и география</span>
          </div>
          <div className="text-slate-700">
            {supplier.city_or_regions.length > 0
              ? supplier.city_or_regions.slice(0, 4).join(", ")
              : "Регион не указан"}
          </div>
          <div className="line-clamp-2 text-slate-600">
            {supplier.delivery_terms || <span className="text-slate-400">Условия доставки не указаны</span>}
          </div>
        </div>

        <div className="space-y-1">
          <div className="flex items-center gap-1 font-medium text-slate-500">
            <FileCheck2 className="h-3.5 w-3.5 text-slate-400" />
            <span>Документы и риски</span>
          </div>
          {supplier.certificates_and_compliance.length > 0 ? (
            <div className="flex flex-wrap gap-1">
              {supplier.certificates_and_compliance.slice(0, 4).map((cert) => (
                <span
                  key={cert}
                  className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[11px] text-slate-700"
                >
                  {cert}
                </span>
              ))}
            </div>
          ) : (
            <div className="text-slate-400">Сертификаты не указаны</div>
          )}
          {supplier.score_breakdown.risk_flags.length > 0 ? (
            <div className="flex items-start gap-1 text-[11px] text-amber-700">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span className="line-clamp-2">{supplier.score_breakdown.risk_flags[0]}</span>
            </div>
          ) : null}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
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
            <span className="inline-flex max-w-xs items-center gap-1 truncate rounded-md bg-amber-50 px-2 py-1 text-[11px] text-amber-800">
              <StickyNote className="h-3 w-3 shrink-0" />
              <span className="truncate">{supplier.notes}</span>
            </span>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onOpenDetails(supplier)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
          >
            Подробнее и цитаты
          </button>
          <button
            type="button"
            onClick={() => onOpenRfq(supplier)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-slate-800"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Запросить КП</span>
          </button>
        </div>
      </div>
    </article>
  );
}
