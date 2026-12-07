import { Award, CheckCircle2, Loader2, Send, X } from "lucide-react";
import { useEffect, useState } from "react";
import { compareSuppliers } from "../api";
import type { CompareResponse, SupplierCard } from "../types";
import { DADATA_STATUS_LABELS, SUPPLIER_TYPE_LABELS, formatAgeYears } from "../utils";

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

  const selectedIds = suppliers.map((s) => s.id);

  useEffect(() => {
    if (suppliers.length < 2) return;
    const cached = existingComparisons.find((c) => sameIdSet(c.supplier_ids, selectedIds));
    if (cached) {
      setResult(cached);
      setError(null);
      return;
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
  }, [selectedIds.join(",")]);

  if (suppliers.length < 2) return null;

  const notesBySupplier = new Map(
    (result?.per_supplier_notes || []).map((n) => [n.supplier_id, n]),
  );
  const recommended = suppliers.find((s) => s.id === result?.recommended_supplier_id);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-3 sm:p-5" onClick={onClose}>
      <div
        className="flex max-h-[92vh] w-full max-w-6xl flex-col rounded-2xl bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Сравнение поставщиков ({suppliers.length})
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Сопоставление коммерческих условий, ЕГРЮЛ и рекомендация по первому контакту
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Закрыть сравнение"
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4 text-xs">
          {loading ? (
            <div className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-slate-50 py-10 text-slate-600">
              <Loader2 className="h-4 w-4 animate-spin text-teal-600" />
              <span>Сравниваем условия и готовим рекомендацию (Gemini 3.8 Flash)...</span>
            </div>
          ) : error ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-rose-700">
              {error}
            </div>
          ) : result ? (
            <div className="rounded-xl border border-teal-200 bg-teal-50/60 p-4">
              <div className="flex flex-wrap items-center gap-2">
                <Award className="h-4 w-4 text-teal-700" />
                <span className="font-semibold text-teal-900">
                  Рекомендация для первого контакта:{" "}
                  {recommended ? recommended.company_name : result.recommended_supplier_id}
                </span>
              </div>
              <p className="mt-1.5 text-sm font-medium text-slate-900">
                {result.recommendation_headline}
              </p>
              <p className="mt-1 leading-relaxed text-slate-700">{result.recommendation_reasoning}</p>

              {result.checklist_before_order.length > 0 ? (
                <div className="mt-3 border-t border-teal-200/70 pt-2.5">
                  <div className="font-semibold text-slate-800">Чеклист перед первым заказом:</div>
                  <ul className="mt-1 grid grid-cols-1 gap-1 sm:grid-cols-2">
                    {result.checklist_before_order.map((item) => (
                      <li key={item} className="flex items-start gap-1.5 text-slate-700">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-teal-600" />
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}

          <div className="overflow-x-auto rounded-xl border border-slate-200">
            <table className="w-full min-w-[720px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50">
                  <th className="w-44 p-3 font-semibold text-slate-600">Критерий</th>
                  {suppliers.map((s) => {
                    const isRec = result?.recommended_supplier_id === s.id;
                    return (
                      <th key={s.id} className="p-3 align-top">
                        <div className="flex items-center gap-1.5">
                          <span className="text-sm font-semibold text-slate-900">{s.company_name}</span>
                          {isRec ? (
                            <span className="rounded bg-teal-600 px-1.5 py-0.5 text-[10px] font-medium text-white">
                              Топ выбор
                            </span>
                          ) : null}
                        </div>
                        <div className="mt-0.5 font-normal text-slate-500">{s.domain}</div>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                <tr>
                  <td className="bg-slate-50/50 p-3 font-medium text-slate-600">Оценка (0-100)</td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 font-bold text-slate-900 tabular-nums">
                      {s.score} / 100
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-slate-50/50 p-3 font-medium text-slate-600">Профиль</td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-slate-700">
                      {SUPPLIER_TYPE_LABELS[s.supplier_type]}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-slate-50/50 p-3 font-medium text-slate-600">ЕГРЮЛ (DaData)</td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-slate-700">
                      {s.dadata ? (
                        <div>
                          <div className="font-medium text-emerald-700">
                            {DADATA_STATUS_LABELS[s.dadata.status || ""] || s.dadata.status}
                            {s.dadata.age_years !== null
                              ? ` · ${formatAgeYears(s.dadata.age_years)}`
                              : ""}
                          </div>
                          <div className="text-[11px] text-slate-500 tabular-nums">
                            ИНН {s.dadata.inn}
                          </div>
                        </div>
                      ) : (
                        <span className="text-slate-400">ИНН не найден</span>
                      )}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-slate-50/50 p-3 font-medium text-slate-600">Цена</td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-slate-800">
                      {s.price_info || <span className="text-slate-400">Не указана</span>}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-slate-50/50 p-3 font-medium text-slate-600">Мин. заказ (MOQ)</td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-slate-800">
                      {s.min_order || <span className="text-slate-400">Не указан</span>}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-slate-50/50 p-3 font-medium text-slate-600">Доставка и регионы</td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-slate-700">
                      <div>{s.city_or_regions.join(", ") || "-"}</div>
                      <div className="mt-1 text-slate-500">{s.delivery_terms || "Условия не указаны"}</div>
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-slate-50/50 p-3 font-medium text-slate-600">Сертификаты / ЭДО</td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-slate-700">
                      {s.certificates_and_compliance.length > 0
                        ? s.certificates_and_compliance.join(", ")
                        : <span className="text-slate-400">Не указаны</span>}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="bg-slate-50/50 p-3 font-medium text-slate-600">Контакты</td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3 text-slate-700">
                      {s.phones[0] ? <div>{s.phones[0]}</div> : null}
                      {s.emails[0] ? <div className="text-slate-500">{s.emails[0]}</div> : null}
                      {!s.phones[0] && !s.emails[0] ? (
                        <span className="text-slate-400">Нет прямых контактов</span>
                      ) : null}
                    </td>
                  ))}
                </tr>
                {result ? (
                  <tr>
                    <td className="bg-slate-50/50 p-3 font-medium text-slate-600">Выводы AI</td>
                    {suppliers.map((s) => {
                      const note = notesBySupplier.get(s.id);
                      return (
                        <td key={s.id} className="space-y-1.5 p-3 align-top">
                          {note ? (
                            <>
                              {note.strengths.map((st) => (
                                <div key={st} className="text-emerald-700">
                                  + {st}
                                </div>
                              ))}
                              {note.gaps.map((g) => (
                                <div key={g} className="text-amber-700">
                                  - {g}
                                </div>
                              ))}
                              {note.best_for ? (
                                <div className="pt-1 text-slate-600">
                                  <span className="font-medium">Подходит для:</span> {note.best_for}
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
                  <td className="bg-slate-50/50 p-3 font-medium text-slate-600">Действие</td>
                  {suppliers.map((s) => (
                    <td key={s.id} className="p-3">
                      <button
                        type="button"
                        onClick={() => {
                          onClose();
                          onOpenRfq(s);
                        }}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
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
