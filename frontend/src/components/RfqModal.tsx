import { Check, Copy, Loader2, Mail, MessageSquare, Send, X } from "lucide-react";
import { useEffect, useState } from "react";
import { generateRfq } from "../api";
import type { RfqResponse, SupplierCard, SupplierStatus } from "../types";

interface RfqModalProps {
  supplier: SupplierCard | null;
  defaultRequirements: string[];
  onClose: () => void;
  onMarkRfqSent: (supplierId: string, status: SupplierStatus) => Promise<void>;
}

export function RfqModal({
  supplier,
  defaultRequirements,
  onClose,
  onMarkRfqSent,
}: RfqModalProps) {
  const [channel, setChannel] = useState<"telegram" | "email">("telegram");
  const [customReqInput, setCustomReqInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rfq, setRfq] = useState<RfqResponse | null>(null);
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [copied, setCopied] = useState(false);

  const runGenerate = async (
    target: SupplierCard,
    ch: "telegram" | "email",
    extraInput: string,
  ) => {
    setLoading(true);
    setError(null);
    try {
      const extras = extraInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await generateRfq(target.id, {
        channel: ch,
        custom_requirements: [...defaultRequirements, ...extras],
      });
      setRfq(res);
      setSubject(res.subject || "");
      setMessage(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось сгенерировать запрос КП");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!supplier) return;
    setRfq(null);
    setSubject("");
    setMessage("");
    setCustomReqInput("");
    const initialChannel = supplier.messengers.length > 0 || supplier.emails.length === 0 ? "telegram" : "email";
    setChannel(initialChannel);
    void runGenerate(supplier, initialChannel, "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [supplier?.id]);

  if (!supplier) return null;

  const handleCopy = async () => {
    const textToCopy = channel === "email" && subject ? `Тема: ${subject}\n\n${message}` : message;
    try {
      await navigator.clipboard.writeText(textToCopy);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Ignore clipboard failure
    }
  };

  const handleChannelChange = (nextChannel: "telegram" | "email") => {
    setChannel(nextChannel);
    void runGenerate(supplier, nextChannel, customReqInput);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4" onClick={onClose}>
      <div
        className="flex max-h-[90vh] w-full max-w-2xl flex-col rounded-2xl bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Запрос коммерческого предложения (RFQ)
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              {supplier.company_name} ({supplier.domain}) - спрашиваем только недостающие условия
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Закрыть окно RFQ"
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1">
              <button
                type="button"
                onClick={() => handleChannelChange("telegram")}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium transition ${
                  channel === "telegram"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                <MessageSquare className="h-3.5 w-3.5" />
                <span>Telegram / WhatsApp</span>
              </button>
              <button
                type="button"
                onClick={() => handleChannelChange("email")}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium transition ${
                  channel === "email"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                <Mail className="h-3.5 w-3.5" />
                <span>Email</span>
              </button>
            </div>

            <button
              type="button"
              disabled={loading}
              onClick={() => void runGenerate(supplier, channel, customReqInput)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              Перегенерировать
            </button>
          </div>

          {rfq && rfq.missing_fields.length > 0 ? (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <div className="font-medium text-slate-700">Что не нашли на сайте и уточняем в письме:</div>
              <ul className="mt-1.5 list-inside list-disc space-y-0.5 text-slate-600">
                {rfq.missing_fields.map((f) => (
                  <li key={f}>{f}</li>
                ))}
              </ul>
            </div>
          ) : null}

          <div>
            <label htmlFor="rfq-extra" className="mb-1 block font-medium text-slate-600">
              Дополнительные условия для запроса (через запятую)
            </label>
            <div className="flex gap-2">
              <input
                id="rfq-extra"
                type="text"
                value={customReqInput}
                onChange={(e) => setCustomReqInput(e.target.value)}
                placeholder="Например: отсрочка 14 дней, тестовая партия 20 кг"
                className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-900 focus:border-teal-600 focus:outline-none"
              />
              <button
                type="button"
                disabled={loading}
                onClick={() => void runGenerate(supplier, channel, customReqInput)}
                className="rounded-lg bg-teal-600 px-3 py-1.5 font-medium text-white hover:bg-teal-700 disabled:bg-slate-300"
              >
                Применить
              </button>
            </div>
          </div>

          {loading ? (
            <div className="flex items-center justify-center gap-2 py-10 text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin text-teal-600" />
              <span>Составляем деловой запрос КП (Gemini 3.8 Flash)...</span>
            </div>
          ) : error ? (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-rose-700">
              {error}
            </div>
          ) : (
            <div className="space-y-3">
              {channel === "email" ? (
                <div>
                  <label htmlFor="rfq-subject" className="mb-1 block font-medium text-slate-600">
                    Тема письма
                  </label>
                  <input
                    id="rfq-subject"
                    type="text"
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs text-slate-900 focus:border-teal-600 focus:outline-none"
                  />
                </div>
              ) : null}

              <div>
                <label htmlFor="rfq-message" className="mb-1 block font-medium text-slate-600">
                  Текст сообщения (можно отредактировать)
                </label>
                <textarea
                  id="rfq-message"
                  rows={8}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 p-3 text-xs leading-relaxed text-slate-900 focus:border-teal-600 focus:outline-none"
                />
              </div>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 px-5 py-3.5 text-xs">
          <div className="text-slate-500">
            {channel === "email" && supplier.emails[0] ? `Кому: ${supplier.emails[0]}` : null}
            {channel === "telegram" && supplier.messengers[0] ? `Канал: ${supplier.messengers[0]}` : null}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={!message || loading}
              onClick={() => void handleCopy()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-600" />
                  <span>Скопировано</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" />
                  <span>Скопировать текст</span>
                </>
              )}
            </button>

            <button
              type="button"
              disabled={loading}
              onClick={async () => {
                await onMarkRfqSent(supplier.id, "rfq_sent");
                onClose();
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" />
              <span>Отметить "Запросили КП"</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
