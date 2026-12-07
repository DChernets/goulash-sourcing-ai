import {
  AlertTriangle,
  Building2,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  Loader2,
  MapPin,
  RefreshCw,
  SearchCheck,
  Send,
  Star,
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
  formatDisplayUrl,
  formatRuDate,
  getMessengerHref,
  getTelegramContactInfo,
  messengerLabel,
  sortMessengersByReachability,
  telHref,
  unwrapExternalUrl,
} from "../utils";

interface SupplierDrawerProps {
  supplier: SupplierCard | null;
  isRefreshing: boolean;
  isCheckingReviews?: boolean;
  onClose: () => void;
  onSaveMeta: (id: string, payload: { status?: SupplierStatus; notes?: string }) => Promise<void>;
  onRefreshSupplier: (id: string) => Promise<void>;
  onCheckReviews: (id: string) => Promise<void>;
  onOpenRfq: (supplier: SupplierCard) => void;
}

export function SupplierDrawer({
  supplier,
  isRefreshing,
  isCheckingReviews = false,
  onClose,
  onSaveMeta,
  onRefreshSupplier,
  onCheckReviews,
  onOpenRfq,
}: SupplierDrawerProps) {
  const [notes, setNotes] = useState("");
  const [savingNotes, setSavingNotes] = useState(false);
  const [copiedValue, setCopiedValue] = useState<string | null>(null);

  useEffect(() => {
    setNotes(supplier?.notes ?? "");
  }, [supplier?.id, supplier?.notes]);

  useEffect(() => {
    if (!supplier) return undefined;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [supplier, onClose]);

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
    <div
      className="fixed inset-0 z-50 flex justify-end bg-[var(--overlay)]"
      onClick={onClose}
    >
      <aside
        className="flex h-full w-full max-w-2xl flex-col border-l border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text)] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-[var(--card-border)] px-5 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-bold text-[var(--text)]">{supplier.company_name}</h2>
              <span className="rounded-md border border-[var(--card-border)] bg-[var(--surface)] px-2 py-0.5 text-xs font-medium text-[var(--text-muted)]">
                {SUPPLIER_TYPE_LABELS[supplier.supplier_type]}
              </span>
              <span className="mono-nums rounded-md border border-[var(--primary-border)] bg-[var(--primary-soft)] px-2 py-0.5 text-xs font-bold text-[var(--c-link)]">
                Оценка: {supplier.score}/100
              </span>
              {supplier.rating ? (
                <span className="inline-flex items-center gap-1 rounded-md border border-[var(--badge-amber-border)] bg-[var(--badge-amber-bg)] px-2 py-0.5 text-xs font-medium text-[var(--c-amber)]">
                  <Star className="h-3 w-3 fill-current" />
                  <span className="mono-nums">{supplier.rating.toFixed(1)}</span>
                </span>
              ) : null}
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[var(--text-muted)]">
              <a
                href={supplier.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-[var(--c-link)] hover:underline"
              >
                <span className="break-all">{formatDisplayUrl(supplier.source_url)}</span>
                <ExternalLink className="h-3 w-3 shrink-0" />
              </a>
              {supplier.maps_url && supplier.maps_url !== supplier.source_url ? (
                <a
                  href={supplier.maps_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-[var(--c-amber)] hover:underline"
                >
                  <MapPin className="h-3 w-3" />
                  <span>На карте</span>
                </a>
              ) : null}
              <span>Проверено: {formatRuDate(supplier.scraped_at)}</span>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Закрыть карточку"
            className="rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3">
            <div className="flex flex-wrap items-center gap-1.5">
              {(Object.keys(STATUS_LABELS) as SupplierStatus[]).map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => void onSaveMeta(supplier.id, { status: st })}
                  className={`rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
                    supplier.status === st
                      ? "border-[var(--primary)] bg-[var(--primary)] text-white"
                      : "border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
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
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs font-semibold text-[var(--text)] hover:bg-[var(--surface-hover)] disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin" : ""}`} />
                <span>Обновить</span>
              </button>
              <button
                type="button"
                onClick={() => onOpenRfq(supplier)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--primary-hover)]"
              >
                <Send className="h-3.5 w-3.5" />
                <span>Запросить КП</span>
              </button>
            </div>
          </div>

          {/* Contacts */}
          <section className="space-y-2">
            <h3 className="text-xs font-bold tracking-wide text-[var(--text-muted)] uppercase">
              Контакты для связи
            </h3>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {supplier.phones.map((phone) => (
                <div
                  key={phone}
                  className="flex items-center justify-between rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-3 py-2 text-xs"
                >
                  <a href={telHref(phone)} className="font-semibold text-[var(--text)] hover:text-[var(--c-link)]">
                    {phone}
                  </a>
                  <button
                    type="button"
                    onClick={() => void copyText(phone)}
                    className="text-[var(--text-dim)] hover:text-[var(--text)]"
                    title="Скопировать"
                  >
                    {copiedValue === phone ? (
                      <Check className="h-3.5 w-3.5 text-[var(--c-green)]" />
                    ) : (
                      <Copy className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>
              ))}
              {supplier.emails.map((email) => (
                <div
                  key={email}
                  className="flex items-center justify-between rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-3 py-2 text-xs"
                >
                  <a
                    href={`mailto:${email}`}
                    className="truncate font-semibold text-[var(--text)] hover:text-[var(--c-link)]"
                  >
                    {email}
                  </a>
                  <button
                    type="button"
                    onClick={() => void copyText(email)}
                    className="text-[var(--text-dim)] hover:text-[var(--text)]"
                    title="Скопировать"
                  >
                    {copiedValue === email ? (
                      <Check className="h-3.5 w-3.5 text-[var(--c-green)]" />
                    ) : (
                      <Copy className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>
              ))}
              {sortMessengersByReachability(supplier.messengers, supplier.telegram_contacts).map(
                (m) => {
                  const tg = getTelegramContactInfo(m, supplier.telegram_contacts);
                  const isChannel = Boolean(tg && !tg.canDm);
                  const href = getMessengerHref(m, supplier.telegram_contacts);
                  return (
                    <div
                      key={m}
                      className="flex items-center justify-between rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-3 py-2 text-xs"
                    >
                      <a
                        href={href}
                        target="_blank"
                        rel="noreferrer"
                        className={`inline-flex items-center gap-1 truncate font-semibold hover:underline ${
                          isChannel ? "text-[var(--text-muted)]" : "text-[var(--c-link)]"
                        }`}
                      >
                        <span className="truncate">
                          {messengerLabel(m, supplier.telegram_contacts, true)}
                        </span>
                        <ExternalLink className="h-3 w-3 shrink-0" />
                      </a>
                      <button
                        type="button"
                        onClick={() => void copyText(href)}
                        className="text-[var(--text-dim)] hover:text-[var(--text)]"
                        title="Скопировать"
                      >
                        {copiedValue === href ? (
                          <Check className="h-3.5 w-3.5 text-[var(--c-green)]" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                      </button>
                    </div>
                  );
                },
              )}
            </div>
            {supplier.phones.length === 0 &&
            supplier.emails.length === 0 &&
            supplier.messengers.length === 0 ? (
              <p className="text-xs text-[var(--text-dim)]">Прямые контакты на сайте не найдены.</p>
            ) : null}
          </section>

          {/* Commercial Terms */}
          <section className="space-y-2">
            <h3 className="text-xs font-bold tracking-wide text-[var(--text-muted)] uppercase">
              Коммерческие условия и ассортимент
            </h3>
            <div className="space-y-2 rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5 text-xs">
              {supplier.product_assortment_summary ? (
                <p className="text-[var(--text)]">{supplier.product_assortment_summary}</p>
              ) : null}
              <div className="grid grid-cols-1 gap-2 border-t border-[var(--card-border)] pt-2 sm:grid-cols-2">
                <div>
                  <span className="text-[var(--text-muted)]">Цена: </span>
                  <span className="font-semibold text-[var(--text)]">
                    {supplier.price_info || "Не указана на сайте"}
                  </span>
                </div>
                <div>
                  <span className="text-[var(--text-muted)]">Мин. заказ (MOQ): </span>
                  <span className="font-semibold text-[var(--text)]">
                    {supplier.min_order || "Не указан на сайте"}
                  </span>
                </div>
                <div className="sm:col-span-2">
                  <span className="text-[var(--text-muted)]">Доставка: </span>
                  <span className="text-[var(--text)]">
                    {supplier.delivery_terms || "Не указана на сайте"}
                  </span>
                </div>
                {supplier.address ? (
                  <div className="sm:col-span-2">
                    <span className="text-[var(--text-muted)]">Адрес (Карты): </span>
                    <span className="text-[var(--text)]">{supplier.address}</span>
                  </div>
                ) : null}
                <div className="sm:col-span-2">
                  <span className="text-[var(--text-muted)]">Регионы работы: </span>
                  <span className="text-[var(--text)]">
                    {supplier.city_or_regions.length > 0
                      ? supplier.city_or_regions.join(", ")
                      : "Не указаны"}
                  </span>
                </div>
                <div className="sm:col-span-2">
                  <span className="text-[var(--text-muted)]">Документы / сертификаты: </span>
                  <span className="text-[var(--text)]">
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
            <h3 className="flex items-center gap-1.5 text-xs font-bold tracking-wide text-[var(--text-muted)] uppercase">
              <Building2 className="h-3.5 w-3.5" />
              <span>Проверка контрагента (ЕГРЮЛ / DaData)</span>
            </h3>
            {dd ? (
              <div className="space-y-1.5 rounded-xl border border-[var(--badge-green-border)] bg-[var(--badge-green-bg)] p-3.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-[var(--text)]">{dd.short_name || dd.full_name}</span>
                  <span className="rounded border border-[var(--badge-green-border)] bg-[var(--card-bg)] px-2 py-0.5 font-semibold text-[var(--c-green)]">
                    {DADATA_STATUS_LABELS[dd.status || ""] || dd.status}
                  </span>
                </div>
                <div className="grid grid-cols-1 gap-1.5 text-[var(--text)] sm:grid-cols-2">
                  <div className="mono-nums">ИНН: {dd.inn}</div>
                  <div className="mono-nums">ОГРН: {dd.ogrn || "-"}</div>
                  <div>
                    На рынке:{" "}
                    {dd.age_years !== null
                      ? `${formatAgeYears(dd.age_years)} (с ${dd.registration_date})`
                      : "-"}
                  </div>
                  <div>
                    ОКВЭД: {dd.okved || "-"} {dd.okved_name ? `(${dd.okved_name})` : ""}
                  </div>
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
              <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3 text-xs text-[var(--text-muted)]">
                ИНН или однозначное юрлицо на сайте не найдены - уточните реквизиты в запросе КП.
              </div>
            )}
          </section>

          {/* Grounded Reviews & Reputation */}
          <section className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h3 className="flex items-center gap-1.5 text-xs font-bold tracking-wide text-[var(--text-muted)] uppercase">
                <SearchCheck className="h-3.5 w-3.5" />
                <span>Отзывы и репутация в сети</span>
              </h3>
              <button
                type="button"
                disabled={isCheckingReviews}
                onClick={() => void onCheckReviews(supplier.id)}
                className="inline-flex items-center gap-1 rounded-md border border-[var(--card-border)] bg-[var(--surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--text)] hover:bg-[var(--surface-hover)] disabled:opacity-50"
              >
                {isCheckingReviews ? (
                  <Loader2 className="h-3 w-3 animate-spin text-[var(--primary)]" />
                ) : (
                  <SearchCheck className="h-3 w-3 text-[var(--primary)]" />
                )}
                <span>
                  {isCheckingReviews
                    ? "Ищем отзывы..."
                    : supplier.reputation
                      ? "Обновить отзывы"
                      : "Проверить отзывы"}
                </span>
              </button>
            </div>

            {supplier.reputation ? (
              <div className="space-y-2 rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span
                    className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${
                      supplier.reputation.sentiment === "positive"
                        ? "bg-[var(--badge-green-bg)] text-[var(--c-green)]"
                        : supplier.reputation.sentiment === "negative"
                          ? "bg-[var(--badge-red-bg)] text-[var(--c-red)]"
                          : supplier.reputation.sentiment === "mixed"
                            ? "bg-[var(--badge-amber-bg)] text-[var(--c-amber)]"
                            : "bg-[var(--card-bg)] text-[var(--text-muted)]"
                    }`}
                  >
                    {supplier.reputation.sentiment === "positive"
                      ? "Положительные отзывы"
                      : supplier.reputation.sentiment === "mixed"
                        ? "Смешанные отзывы"
                        : supplier.reputation.sentiment === "negative"
                          ? "Есть негативные отзывы"
                          : "Отзывы не найдены"}
                  </span>
                  {supplier.reputation.rating_estimate ? (
                    <span className="mono-nums font-bold text-[var(--c-amber)]">
                      ★ {supplier.reputation.rating_estimate.toFixed(1)}
                    </span>
                  ) : null}
                </div>

                {supplier.reputation.summary ? (
                  <p className="leading-relaxed text-[var(--text)]">{supplier.reputation.summary}</p>
                ) : null}

                {supplier.reputation.pros.length > 0 ? (
                  <ul className="space-y-0.5 text-[var(--c-green)]">
                    {supplier.reputation.pros.map((p) => (
                      <li key={p}>+ {p}</li>
                    ))}
                  </ul>
                ) : null}

                {supplier.reputation.cons.length > 0 ? (
                  <ul className="space-y-0.5 text-[var(--c-amber)]">
                    {supplier.reputation.cons.map((c) => (
                      <li key={c}>- {c}</li>
                    ))}
                  </ul>
                ) : null}

                {(supplier.reputation.snippets || []).length > 0 ? (
                  <div className="space-y-1.5 border-t border-[var(--card-border)] pt-2">
                    <div className="text-[11px] font-medium text-[var(--text-dim)]">
                      Примеры отзывов:
                    </div>
                    {(supplier.reputation.snippets || []).map((sn, idx) => (
                      <div
                        key={`${sn.platform}-${idx}`}
                        className="rounded-lg border border-[var(--card-border)] bg-[var(--card-bg)] p-2.5 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-dim)]">
                          <span className="font-semibold text-[var(--text)]">
                            {sn.platform}
                            {sn.author ? ` · ${sn.author}` : ""}
                            {sn.date ? ` · ${sn.date}` : ""}
                          </span>
                          <div className="flex items-center gap-2">
                            {sn.rating ? (
                              <span className="mono-nums font-bold text-[var(--c-amber)]">
                                ★ {sn.rating.toFixed(1)}
                              </span>
                            ) : null}
                            {sn.url ? (
                              <a
                                href={unwrapExternalUrl(sn.url)}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-0.5 font-medium text-[var(--c-link)] hover:underline"
                              >
                                <span>Открыть</span>
                                <ExternalLink className="h-2.5 w-2.5" />
                              </a>
                            ) : null}
                          </div>
                        </div>
                        <p className="mt-1 italic leading-relaxed text-[var(--text-muted)]">
                          "{sn.quote}"
                        </p>
                      </div>
                    ))}
                  </div>
                ) : null}

                {supplier.reputation.sources.length > 0 ? (
                  <div className="space-y-1 border-t border-[var(--card-border)] pt-2">
                    <div className="text-[11px] font-medium text-[var(--text-dim)]">Источники:</div>
                    <div className="flex flex-wrap gap-2">
                      {supplier.reputation.sources.map((src) => {
                        const cleanUrl = unwrapExternalUrl(src.url);
                        const label =
                          src.title === "2gis.ru"
                            ? "Отзывы в 2ГИС"
                            : src.title === "yandex.ru"
                              ? "Отзывы на Яндекс Картах"
                              : src.title;
                        return (
                          <a
                            key={cleanUrl}
                            href={cleanUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded border border-[var(--card-border)] bg-[var(--card-bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--c-link)] hover:underline"
                          >
                            <span className="max-w-[220px] truncate">{label}</span>
                            <ExternalLink className="h-2.5 w-2.5 shrink-0" />
                          </a>
                        );
                      })}
                    </div>
                  </div>
                ) : null}
              </div>
            ) : (
              <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3 text-xs text-[var(--text-muted)]">
                Отзывы на Яндекс Картах, 2ГИС, Фламп и Отзовике ещё не запрашивались.
              </div>
            )}
          </section>

          {/* Deterministic score breakdown */}
          <section className="space-y-2">
            <h3 className="text-xs font-bold tracking-wide text-[var(--text-muted)] uppercase">
              Разбор оценки ({supplier.score}/100)
            </h3>
            <div className="space-y-2 rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5 text-xs">
              {supplier.score_breakdown.components.map((comp) => {
                const pct = comp.max_points > 0 ? Math.round((comp.points / comp.max_points) * 100) : 0;
                return (
                  <div key={comp.key}>
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[var(--text)]">{comp.label}</span>
                      <span className="mono-nums font-bold text-[var(--text)]">
                        {comp.points}/{comp.max_points}
                      </span>
                    </div>
                    <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-[var(--card-bg)]">
                      <div
                        className="h-full rounded-full"
                        style={{ width: `${pct}%`, backgroundColor: "var(--primary)" }}
                      />
                    </div>
                    <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">{comp.reason}</p>
                  </div>
                );
              })}

              {supplier.score_breakdown.risk_flags.length > 0 ? (
                <div className="mt-2 space-y-1 border-t border-[var(--card-border)] pt-2">
                  {supplier.score_breakdown.risk_flags.map((flag) => (
                    <div key={flag} className="flex items-center gap-1.5 text-[var(--c-amber)]">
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
            <h3 className="text-xs font-bold tracking-wide text-[var(--text-muted)] uppercase">
              Цитаты-основания ({supplier.evidence_quotes.length})
            </h3>
            {supplier.evidence_quotes.length > 0 ? (
              <div className="space-y-2">
                {supplier.evidence_quotes.map((eq, idx) => (
                  <div
                    key={`${eq.field}-${idx}`}
                    className="rounded-lg border border-[var(--card-border)] bg-[var(--surface)] p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--text)]">
                        {FIELD_LABELS[eq.field] || eq.field}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium ${
                          eq.verified
                            ? "bg-[var(--badge-green-bg)] text-[var(--c-green)]"
                            : "bg-[var(--badge-amber-bg)] text-[var(--c-amber)]"
                        }`}
                      >
                        <CheckCircle2 className="h-3 w-3" />
                        <span>{eq.verified ? "Проверено кодом" : "Требует проверки"}</span>
                      </span>
                    </div>
                    <p className="mt-1 italic text-[var(--text-muted)]">"{eq.quote}"</p>
                    <a
                      href={eq.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-1 inline-flex items-center gap-1 break-all text-[11px] text-[var(--c-link)] hover:underline"
                    >
                      <span>{formatDisplayUrl(eq.source_url)}</span>
                      <ExternalLink className="h-2.5 w-2.5 shrink-0" />
                    </a>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-[var(--text-dim)]">Цитаты не извлечены.</p>
            )}
          </section>

          {/* Buyer notes */}
          <section className="space-y-2">
            <h3 className="text-xs font-bold tracking-wide text-[var(--text-muted)] uppercase">
              Заметки закупщика
            </h3>
            <textarea
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Договорённости, контакт менеджера, условия отсрочки..."
              className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] p-2.5 text-xs text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:outline-none"
            />
            <div className="flex justify-end">
              <button
                type="button"
                disabled={savingNotes || notes === supplier.notes}
                onClick={() => void handleSaveNotes()}
                className="rounded-lg bg-[var(--primary)] px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-[var(--primary-hover)] disabled:cursor-not-allowed disabled:opacity-50"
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
