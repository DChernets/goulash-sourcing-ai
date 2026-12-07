import {
  AlertTriangle,
  Building2,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  RefreshCw,
  Send,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import type { SupplierCard, SupplierStatus } from "../types";
import {
  DADATA_STATUS_LABELS,
  FIELD_LABELS,
  STATUS_LABELS,
  SUPPLIER_TYPE_LABELS,
  formatAgeYears,
  formatRuDate,
  messengerLabel,
  telHref,
} from "../utils";

interface SupplierDrawerProps {
  supplier: SupplierCard | null;
  isRefreshing: boolean;
  onClose: () => void;
  onSaveMeta: (id: string, payload: { status?: SupplierStatus; notes?: string }) => Promise<void>;
  onRefreshSupplier: (id: string) => Promise<void>;
  onOpenRfq: (supplier: SupplierCard) => void;
}

export function SupplierDrawer({
  supplier,
  isRefreshing,
  onClose,
  onSaveMeta,
  onRefreshSupplier,
  onOpenRfq,
}: SupplierDrawerProps) {
  const [notes, setNotes] = useState("");
  const [savingNotes, setSavingNotes] = useState(false);
  const [copiedValue, setCopiedValue] = useState<string | null>(null);

  useEffect(() => {
    setNotes(supplier?.notes ?? "");
  }, [supplier?.id, supplier?.notes]);

  if (!supplier) return null;

  const copyText = async (val: string) => {
    try {
      await navigator.clipboard.writeText(val);
      setCopiedValue(val);
      window.setTimeout(() => setCopiedValue(null), 1500);
    } catch {
      // Ignore clipboard failure
    }
  };

  const handleSaveNotes = async () => {
    setSavingNotes(true);
    try {
      await onSaveMeta(supplier.id, { notes });
    } finally {
      setSavingNotes(false);
    }
  };

  const dd = supplier.dadata;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40" onClick={onClose}>
      <aside
        className="flex h-full w-full max-w-2xl flex-col bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold text-slate-900">{supplier.company_name}</h2>
              <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-700">
                {SUPPLIER_TYPE_LABELS[supplier.supplier_type]}
              </span>
              <span className="rounded-md border border-teal-200 bg-teal-50 px-2 py-0.5 text-xs font-semibold text-teal-800 tabular-nums">
                Оценка: {supplier.score}/100
              </span>
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
              <a
                href={supplier.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-teal-700 hover:underline"
              >
                <span>{supplier.source_url}</span>
                <ExternalLink className="h-3 w-3" />
              </a>
              <span>Проверено: {formatRuDate(supplier.scraped_at)}</span>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Закрыть карточку"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4 text-sm">
          {/* Quick workflow bar */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3">
            <div className="flex flex-wrap items-center gap-1.5">
              {(Object.keys(STATUS_LABELS) as SupplierStatus[]).map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => void onSaveMeta(supplier.id, { status: st })}
                  className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                    supplier.status === st
                      ? "border-teal-600 bg-teal-600 text-white"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {STATUS_LABELS[st]}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={isRefreshing}
                onClick={() => void onRefreshSupplier(supplier.id)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin" : ""}`} />
                <span>Обновить с сайта</span>
              </button>
              <button
                type="button"
                onClick={() => onOpenRfq(supplier)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
              >
                <Send className="h-3.5 w-3.5" />
                <span>Запросить КП</span>
              </button>
            </div>
          </div>

          {/* Contacts */}
          <section className="space-y-2">
            <h3 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
              Контакты для связи
            </h3>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {supplier.phones.map((phone) => (
                <div
                  key={phone}
                  className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs"
                >
                  <a href={telHref(phone)} className="font-medium text-slate-800 hover:text-teal-700">
                    {phone}
                  </a>
                  <button
                    type="button"
                    onClick={() => void copyText(phone)}
                    className="text-slate-400 hover:text-slate-700"
                    title="Скопировать"
                  >
                    {copiedValue === phone ? (
                      <Check className="h-3.5 w-3.5 text-emerald-600" />
                    ) : (
                      <Copy className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>
              ))}
              {supplier.emails.map((email) => (
                <div
                  key={email}
                  className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs"
                >
                  <a href={`mailto:${email}`} className="truncate font-medium text-slate-800 hover:text-teal-700">
                    {email}
                  </a>
                  <button
                    type="button"
                    onClick={() => void copyText(email)}
                    className="text-slate-400 hover:text-slate-700"
                    title="Скопировать"
                  >
                    {copiedValue === email ? (
                      <Check className="h-3.5 w-3.5 text-emerald-600" />
                    ) : (
                      <Copy className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>
              ))}
              {supplier.messengers.map((m) => (
                <div
                  key={m}
                  className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs"
                >
                  <a
                    href={m}
                    target="_blank"
                    rel="noreferrer"
                    className="truncate font-medium text-teal-700 hover:underline"
                  >
                    {messengerLabel(m)}
                  </a>
                  <button
                    type="button"
                    onClick={() => void copyText(m)}
                    className="text-slate-400 hover:text-slate-700"
                    title="Скопировать"
                  >
                    {copiedValue === m ? (
                      <Check className="h-3.5 w-3.5 text-emerald-600" />
                    ) : (
                      <Copy className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>
              ))}
            </div>
            {supplier.phones.length === 0 &&
            supplier.emails.length === 0 &&
            supplier.messengers.length === 0 ? (
              <p className="text-xs text-slate-400">Прямые контакты на сайте не найдены.</p>
            ) : null}
          </section>

          {/* Commercial Terms */}
          <section className="space-y-2">
            <h3 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
              Коммерческие условия и ассортимент
            </h3>
            <div className="rounded-xl border border-slate-200 p-3.5 text-xs space-y-2">
              {supplier.product_assortment_summary ? (
                <p className="text-slate-700">{supplier.product_assortment_summary}</p>
              ) : null}
              <div className="grid grid-cols-1 gap-2 border-t border-slate-100 pt-2 sm:grid-cols-2">
                <div>
                  <span className="text-slate-500">Цена: </span>
                  <span className="font-medium text-slate-900">
                    {supplier.price_info || "Не указана на сайте"}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500">Мин. заказ (MOQ): </span>
                  <span className="font-medium text-slate-900">
                    {supplier.min_order || "Не указан на сайте"}
                  </span>
                </div>
                <div className="sm:col-span-2">
                  <span className="text-slate-500">Доставка: </span>
                  <span className="text-slate-800">
                    {supplier.delivery_terms || "Не указана на сайте"}
                  </span>
                </div>
                <div className="sm:col-span-2">
                  <span className="text-slate-500">Регионы работы: </span>
                  <span className="text-slate-800">
                    {supplier.city_or_regions.length > 0
                      ? supplier.city_or_regions.join(", ")
                      : "Не указаны"}
                  </span>
                </div>
                <div className="sm:col-span-2">
                  <span className="text-slate-500">Документы / сертификаты: </span>
                  <span className="text-slate-800">
                    {supplier.certificates_and_compliance.length > 0
                      ? supplier.certificates_and_compliance.join(", ")
                      : "Не указаны на сайте"}
                  </span>
                </div>
              </div>
            </div>
          </section>

          {/* DaData EGRUL */}
          <section className="space-y-2">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-slate-500 uppercase">
              <Building2 className="h-3.5 w-3.5" />
              <span>Проверка контрагента (ЕГРЮЛ / DaData)</span>
            </h3>
            {dd ? (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-3.5 text-xs space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">{dd.short_name || dd.full_name}</span>
                  <span className="rounded border border-emerald-200 bg-white px-2 py-0.5 font-medium text-emerald-700">
                    {DADATA_STATUS_LABELS[dd.status || ""] || dd.status}
                  </span>
                </div>
                <div className="grid grid-cols-1 gap-1.5 text-slate-700 sm:grid-cols-2">
                  <div className="tabular-nums">ИНН: {dd.inn}</div>
                  <div className="tabular-nums">ОГРН: {dd.ogrn || "-"}</div>
                  <div>
                    На рынке:{" "}
                    {dd.age_years !== null
                      ? `${formatAgeYears(dd.age_years)} (с ${dd.registration_date})`
                      : "-"}
                  </div>
                  <div>ОКВЭД: {dd.okved || "-"} {dd.okved_name ? `(${dd.okved_name})` : ""}</div>
                  {dd.management_name ? (
                    <div className="sm:col-span-2">
                      Руководитель: {dd.management_name}
                      {dd.management_post ? ` (${dd.management_post})` : ""}
                    </div>
                  ) : null}
                  {dd.address ? <div className="sm:col-span-2">Адрес: {dd.address}</div> : null}
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-500">
                ИНН или однозначное юрлицо на сайте не найдены - уточните реквизиты в запросе КП.
              </div>
            )}
          </section>

          {/* Deterministic score breakdown */}
          <section className="space-y-2">
            <h3 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
              Разбор оценки ({supplier.score}/100)
            </h3>
            <div className="space-y-2 rounded-xl border border-slate-200 p-3.5 text-xs">
              {supplier.score_breakdown.components.map((comp) => {
                const pct = comp.max_points > 0 ? Math.round((comp.points / comp.max_points) * 100) : 0;
                return (
                  <div key={comp.key}>
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-slate-800">{comp.label}</span>
                      <span className="font-semibold text-slate-700 tabular-nums">
                        {comp.points}/{comp.max_points}
                      </span>
                    </div>
                    <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div className="h-full rounded-full bg-teal-600" style={{ width: `${pct}%` }} />
                    </div>
                    <p className="mt-0.5 text-[11px] text-slate-500">{comp.reason}</p>
                  </div>
                );
              })}

              {supplier.score_breakdown.risk_flags.length > 0 ? (
                <div className="mt-2 space-y-1 border-t border-slate-100 pt-2">
                  {supplier.score_breakdown.risk_flags.map((flag) => (
                    <div key={flag} className="flex items-center gap-1.5 text-amber-700">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      <span>{flag}</span>
                    </div>
                  ))}
                </div>
              ) : null}
            </div>
          </section>

          {/* Evidence quotes */}
          <section className="space-y-2">
            <h3 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
              Цитаты-основания с сайта ({supplier.evidence_quotes.length})
            </h3>
            {supplier.evidence_quotes.length > 0 ? (
              <div className="space-y-2">
                {supplier.evidence_quotes.map((eq, idx) => (
                  <div key={`${eq.field}-${idx}`} className="rounded-lg border border-slate-200 p-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-800">
                        {FIELD_LABELS[eq.field] || eq.field}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium ${
                          eq.verified
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-amber-50 text-amber-700"
                        }`}
                      >
                        <CheckCircle2 className="h-3 w-3" />
                        <span>{eq.verified ? "Проверено кодом" : "Требует проверки"}</span>
                      </span>
                    </div>
                    <p className="mt-1 italic text-slate-600">"{eq.quote}"</p>
                    <a
                      href={eq.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-1 inline-flex items-center gap-1 text-[11px] text-teal-700 hover:underline"
                    >
                      <span>{eq.source_url}</span>
                      <ExternalLink className="h-2.5 w-2.5" />
                    </a>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-400">Цитаты не извлечены.</p>
            )}
          </section>

          {/* Buyer notes */}
          <section className="space-y-2">
            <h3 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
              Заметки закупщика
            </h3>
            <textarea
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Договорённости, контакт менеджера, условия отсрочки..."
              className="w-full rounded-lg border border-slate-300 p-2.5 text-xs text-slate-900 focus:border-teal-600 focus:ring-2 focus:ring-teal-600/15 focus:outline-none"
            />
            <div className="flex justify-end">
              <button
                type="button"
                disabled={savingNotes || notes === supplier.notes}
                onClick={() => void handleSaveNotes()}
                className="rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                {savingNotes ? "Сохраняем..." : "Сохранить заметку"}
              </button>
            </div>
          </section>
        </div>
      </aside>
    </div>
  );
}
