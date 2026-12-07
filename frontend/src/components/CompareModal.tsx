import { Award, CheckCircle2, ExternalLink, Loader2, Send, X } from "lucide-react";
import { useEffect, useState } from "react";
import { compareSuppliers } from "../api";
import type { CompareResponse, SupplierCard } from "../types";
import {
  DADATA_STATUS_LABELS,
  SUPPLIER_TYPE_LABELS,
  formatAgeYears,
  formatDisplayDomain,
  getMessengerHref,
  messengerLabel,
  sortMessengersByReachability,
  telHref,
} from "../utils";
import { EmailActionLink } from "./EmailActionLink";

interface CompareModalProps {
  suppliers: SupplierCard[];
  existingComparisons: CompareResponse[];
  onClose: () => void;
  onOpenRfq: (supplier: SupplierCard) => void;
  onComparisonSaved: (cmp: CompareResponse) => void;
}

function sameIdSet(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false;
  const sa = [...a].sort();
  const sb = [...b].sort();
  return sa.every((v, idx) => v === sb[idx]);
}

export function CompareModal({
  suppliers,
  existingComparisons,
  onClose,
  onOpenRfq,
  onComparisonSaved,
}: CompareModalProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CompareResponse | null>(null);
  const [retryNonce, setRetryNonce] = useState(0);

  const selectedIds = suppliers.map((s) => s.id);

  useEffect(() => {
    if (suppliers.length < 2) return;
    if (retryNonce === 0) {
      const cached = existingComparisons.find((c) => sameIdSet(c.supplier_ids, selectedIds));
      if (cached) {
        setResult(cached);
        setError(null);
        return;
      }
    }

    let cancelled = false;
    setLoading(true);
    setError(null);
    setResult(null);

    compareSuppliers(selectedIds)
      .then((res) => {
        if (!cancelled) {
          setResult(res);
          onComparisonSaved(res);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Не удалось выполнить сравнение");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedIds.join(","), retryNonce]);

  if (suppliers.length < 2) return null;

  const notesBySupplier = new Map(
    (result?.per_supplier_notes || []).map((n) => [n.supplier_id, n]),
  );
  const recommended = suppliers.find((s) => s.id === result?.recommended_supplier_id);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[var(--overlay)] p-3 sm:p-5"
      onClick={onClose}
    >
      <div
        className="flex max-h-[92vh] w-full max-w-6xl flex-col rounded-2xl border border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text)] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-[var(--card-border)] px-5 py-4">
          <div>
            <h2 className="text-base font-bold text-[var(--text)]">
              Сравнение поставщиков ({suppliers.length})
            </h2>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              Сопоставление коммерческих условий, ЕГРЮЛ и рекомендация по первому контакту
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Закрыть сравнение"
            className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4 text-xs">
          {loading ? (
            <div className="flex items-center justify-center gap-2 rounded-xl border border-[var(--card-border)] bg-[var(--surface)] py-10 text-[var(--text-muted)]">
              <Loader2 className="h-4 w-4 animate-spin text-[var(--primary)]" />
              <span>Сравниваем условия и готовим рекомендацию...</span>
            </div>
          ) : error ? (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--badge-red-border)] bg-[var(--badge-red-bg)] p-3 text-[var(--c-red)]">
              <span>{error}</span>
              <button
                type="button"
                onClick={() => setRetryNonce((n) => n + 1)}
                className="rounded-lg border border-[var(--badge-red-border)] bg-[var(--card-bg)] px-3 py-1 text-xs font-semibold text-[var(--text)] hover:bg-[var(--surface-hover)]"
              >
                Повторить
              </button>
            </div>
          ) : result ? (
            <div className="rounded-xl border border-[var(--primary-border)] bg-[var(--primary-soft)] p-4">
              <div className="flex flex-wrap items-center gap-2">
                <Award className="h-4 w-4 text-[var(--c-link)]" />
                <span className="font-bold text-[var(--text)]">
                  Рекомендация для первого контакта:{" "}
                  {recommended ? recommended.company_name : result.recommended_supplier_id}
                </span>
              </div>
              <p className="mt-1.5 text-sm font-semibold text-[var(--text)]">
                {result.recommendation_headline}
              </p>
              <p className="mt-1 leading-relaxed text-[var(--text)] opacity-90">
                {result.recommendation_reasoning}
              </p>

              {result.checklist_before_order.length > 0 ? (
                <div className="mt-3 border-t border-[var(--primary-border)] pt-2.5">
                  <div className="font-semibold text-[var(--text)]">Чеклист перед первым заказом:</div>
                  <ul className="mt-1 grid grid-cols-1 gap-1 sm:grid-cols-2">
                    {result.checklist_before_order.map((item) => (
                      <li key={item} className="flex items-start gap-1.5 text-[var(--text)]">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--c-green)]" />
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}

          <div className="overflow-x-auto rounded-xl border border-[var(--card-border)]">
            <table className="w-full min-w-[720px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--card-border)] bg-[var(--surface)]">
                  <th className="w-44 p-3 font-semibold text-[var(--text-muted)]">Критерий</th>
                  {suppliers.map((s) => {
                    const isRec = result?.recommended_supplier_id === s.id;
                    return (
                      <th key={s.id} className="p-3 align-top">
                        <div className="flex items-center gap-1.5">
                          <span className="text-sm font-bold text-[var(--text)]">
                            {s.company_name}
                          </span>
                          {isRec ? (
                            <span className="rounded bg-[var(--primary)] px-1.5 py-0.5 text-[10px] font-semibold text-white">
                              Топ выбор
                            </span>
                          ) : null}
                        </div>
                        <div className="mt-0.5 font-normal text-[var(--text-muted)]">
                          {formatDisplayDomain(s.domain)}
                        </div>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--card-border)]">
                <tr>
                  <td className="bg-[var(--surface)] p-3 font-semibold text-[var(--text-muted)]">
                    Оценка (0-100)
                  </td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="mono-nums p-3 font-bold text-[var(--text)]">
                      {s.score} / 100
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-[var(--surface)] p-3 font-semibold text-[var(--text-muted)]">
                    Профиль
                  </td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-[var(--text)]">
                      {SUPPLIER_TYPE_LABELS[s.supplier_type]}
                      {s.rating ? ` · ★ ${s.rating.toFixed(1)}` : ""}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-[var(--surface)] p-3 font-semibold text-[var(--text-muted)]">
                    ЕГРЮЛ (DaData)
                  </td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-[var(--text)]">
                      {s.dadata ? (
                        <div>
                          <div className="font-semibold text-[var(--c-green)]">
                            {DADATA_STATUS_LABELS[s.dadata.status || ""] || s.dadata.status}
                            {s.dadata.age_years !== null
                              ? ` · ${formatAgeYears(s.dadata.age_years)}`
                              : ""}
                          </div>
                          <div className="mono-nums text-[11px] text-[var(--text-muted)]">
                            ИНН {s.dadata.inn}
                          </div>
                        </div>
                      ) : (
                        <span className="text-[var(--text-dim)]">ИНН не найден</span>
                      )}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-[var(--surface)] p-3 font-semibold text-[var(--text-muted)]">
                    Цена
                  </td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-[var(--text)]">
                      {s.price_info || <span className="text-[var(--text-dim)]">Не указана</span>}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-[var(--surface)] p-3 font-semibold text-[var(--text-muted)]">
                    Мин. заказ (MOQ)
                  </td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-[var(--text)]">
                      {s.min_order || <span className="text-[var(--text-dim)]">Не указан</span>}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-[var(--surface)] p-3 font-semibold text-[var(--text-muted)]">
                    Доставка и регионы
                  </td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-[var(--text)]">
                      <div>{s.city_or_regions.join(", ") || "-"}</div>
                      <div className="mt-1 text-[var(--text-muted)]">
                        {s.delivery_terms || s.address || "Условия не указаны"}
                      </div>
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-[var(--surface)] p-3 font-semibold text-[var(--text-muted)]">
                    Сертификаты / ЭДО
                  </td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-[var(--text)]">
                      {s.certificates_and_compliance.length > 0 ? (
                        s.certificates_and_compliance.join(", ")
                      ) : (
                        <span className="text-[var(--text-dim)]">Не указаны</span>
                      )}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-[var(--surface)] p-3 font-semibold text-[var(--text-muted)]">
                    Контакты
                  </td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="space-y-1 p-3 text-[var(--text)]">
                      {s.phones[0] ? (
                        <div>
                          <a href={telHref(s.phones[0])} className="hover:text-[var(--c-link)]">
                            {s.phones[0]}
                          </a>
                        </div>
                      ) : null}
                      {s.emails[0] ? (
                        <div>
                          <EmailActionLink email={s.emails[0]} />
                        </div>
                      ) : null}
                      {sortMessengersByReachability(s.messengers, s.telegram_contacts)
                        .slice(0, 2)
                        .map((m) => (
                          <div key={m}>
                            <a
                              href={getMessengerHref(m, s.telegram_contacts)}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-[var(--c-link)] hover:underline"
                            >
                              <span>{messengerLabel(m, s.telegram_contacts)}</span>
                              <ExternalLink className="h-2.5 w-2.5" />
                            </a>
                          </div>
                        ))}
                      {!s.phones[0] && !s.emails[0] && !s.messengers[0] ? (
                        <span className="text-[var(--text-dim)]">Нет прямых контактов</span>
                      ) : null}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-[var(--surface)] p-3 font-semibold text-[var(--text-muted)]">
                    Отзывы в сети
                  </td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-[var(--text)]">
                      {s.reputation && s.reputation.sentiment !== "not_found" ? (
                        <div className="space-y-1">
                          <div className="font-semibold">
                            {s.reputation.sentiment === "positive"
                              ? "Положительные"
                              : s.reputation.sentiment === "mixed"
                                ? "Смешанные"
                                : "Есть негатив"}
                            {s.reputation.rating_estimate
                              ? ` (${s.reputation.rating_estimate.toFixed(1)}★)`
                              : ""}
                          </div>
                          <div className="text-[var(--text-muted)]">{s.reputation.summary}</div>
                        </div>
                      ) : (
                        <span className="text-[var(--text-dim)]">Нет данных</span>
                      )}
                    </td>
                  ))}
                </tr>
                {result ? (
                  <tr>
                    <td className="bg-[var(--surface)] p-3 font-semibold text-[var(--text-muted)]">
                      Выводы AI
                    </td>
                    {suppliers.map((s) => {
                      const note = notesBySupplier.get(s.id);
                      return (
                        <td key={s.id} className="space-y-1.5 p-3 align-top">
                          {note ? (
                            <>
                              {note.strengths.map((st) => (
                                <div key={st} className="text-[var(--c-green)]">
                                  + {st}
                                </div>
                              ))}
                              {note.gaps.map((g) => (
                                <div key={g} className="text-[var(--c-amber)]">
                                  - {g}
                                </div>
                              ))}
                              {note.best_for ? (
                                <div className="pt-1 text-[var(--text-muted)]">
                                  <span className="font-semibold text-[var(--text)]">
                                    Подходит для:
                                  </span>{" "}
                                  {note.best_for}
                                </div>
                              ) : null}
                            </>
                          ) : (
                            "-"
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ) : null}
                <tr>
                  <td className="bg-[var(--surface)] p-3 font-semibold text-[var(--text-muted)]">
                    Действие
                  </td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3">
                      <button
                        type="button"
                        onClick={() => {
                          onClose();
                          onOpenRfq(s);
                        }}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--primary-hover)]"
                      >
                        <Send className="h-3 w-3" />
                        <span>Запросить КП</span>
                      </button>
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
