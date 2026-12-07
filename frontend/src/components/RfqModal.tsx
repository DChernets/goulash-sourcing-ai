import {
  Check,
  Copy,
  ExternalLink,
  Loader2,
  Mail,
  MessageSquare,
  Phone,
  Send,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { generateRfq } from "../api";
import type { RfqResponse, SupplierCard, SupplierStatus } from "../types";
import {
  buildMailtoUrl,
  buildWhatsAppSendUrl,
  messengerLabel,
  parseTelegramLink,
  telHref,
} from "../utils";

const RFQ_PROFILE_STORAGE_KEY = "goulash_rfq_profile";

interface RfqProfile {
  companyName: string;
  volumeAndFrequency: string;
  deliveryAddress: string;
}

function loadSavedProfile(defaultCity: string): RfqProfile {
  try {
    const raw = localStorage.getItem(RFQ_PROFILE_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<RfqProfile>;
      return {
        companyName: parsed.companyName || "",
        volumeAndFrequency: parsed.volumeAndFrequency || "",
        deliveryAddress: parsed.deliveryAddress || defaultCity,
      };
    }
  } catch {
    // Ignore storage error
  }
  return {
    companyName: "",
    volumeAndFrequency: "",
    deliveryAddress: defaultCity,
  };
}

interface RfqModalProps {
  supplier: SupplierCard | null;
  searchCity: string;
  defaultRequirements: string[];
  onClose: () => void;
  onMarkRfqSent: (supplierId: string, status: SupplierStatus) => Promise<void>;
}

export function RfqModal({
  supplier,
  searchCity,
  defaultRequirements,
  onClose,
  onMarkRfqSent,
}: RfqModalProps) {
  const [channel, setChannel] = useState<"telegram" | "email">("telegram");
  const [companyName, setCompanyName] = useState("");
  const [volumeFreq, setVolumeFreq] = useState("");
  const [deliveryAddr, setDeliveryAddr] = useState(searchCity);
  const [customReqInput, setCustomReqInput] = useState("");

  const [selectedMessenger, setSelectedMessenger] = useState<string>("");
  const [selectedEmail, setSelectedEmail] = useState<string>("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rfq, setRfq] = useState<RfqResponse | null>(null);
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [copied, setCopied] = useState(false);

  const persistProfile = (next: RfqProfile) => {
    try {
      localStorage.setItem(RFQ_PROFILE_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage error
    }
  };

  const runGenerate = async (
    target: SupplierCard,
    ch: "telegram" | "email",
    extraInput: string,
    profileOverride?: RfqProfile,
  ) => {
    const prof = profileOverride || {
      companyName,
      volumeAndFrequency: volumeFreq,
      deliveryAddress: deliveryAddr,
    };
    persistProfile(prof);
    setLoading(true);
    setError(null);
    try {
      const extras = extraInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const mergedReqs = Array.from(new Set([...defaultRequirements, ...extras]));
      const res = await generateRfq(target.id, {
        channel: ch,
        company_name: prof.companyName.trim(),
        volume_and_frequency: prof.volumeAndFrequency.trim(),
        delivery_address: prof.deliveryAddress.trim(),
        custom_requirements: mergedReqs,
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
    const saved = loadSavedProfile(searchCity);
    setCompanyName(saved.companyName);
    setVolumeFreq(saved.volumeAndFrequency);
    setDeliveryAddr(saved.deliveryAddress || searchCity);
    setCustomReqInput(defaultRequirements.join(", "));
    setSelectedMessenger(supplier.messengers[0] || "");
    setSelectedEmail(supplier.emails[0] || "");

    const initialChannel =
      supplier.messengers.length > 0 || supplier.emails.length === 0 ? "telegram" : "email";
    setChannel(initialChannel);
    setRfq(null);
    setSubject("");
    setMessage("");
    void runGenerate(supplier, initialChannel, defaultRequirements.join(", "), saved);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [supplier?.id]);

  if (!supplier) return null;

  const copyPayload = async () => {
    const textToCopy = channel === "email" && subject ? `Тема: ${subject}\n\n${message}` : message;
    try {
      await navigator.clipboard.writeText(textToCopy);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Ignore clipboard failure
    }
  };

  const handleChannelChange = (nextChannel: "telegram" | "email") => {
    setChannel(nextChannel);
    void runGenerate(supplier, nextChannel, customReqInput);
  };

  const tgLinks = supplier.messengers.filter((m) => m.toLowerCase().includes("t.me/"));
  const waLinks = supplier.messengers.filter(
    (m) => m.toLowerCase().includes("wa.me/") || m.toLowerCase().includes("whatsapp"),
  );
  const activeMessengerUrl = selectedMessenger || supplier.messengers[0] || "";
  const activeEmailAddr = selectedEmail || supplier.emails[0] || "";

  const parsedTg = activeMessengerUrl ? parseTelegramLink(activeMessengerUrl) : null;
  const waSendUrl = activeMessengerUrl ? buildWhatsAppSendUrl(activeMessengerUrl, message) : null;
  const mailtoHref = activeEmailAddr ? buildMailtoUrl(activeEmailAddr, subject, message) : null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[var(--overlay)] p-4"
      onClick={onClose}
    >
      <div
        className="flex max-h-[92vh] w-full max-w-2xl flex-col rounded-2xl border border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text)] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-[var(--card-border)] px-5 py-4">
          <div>
            <h2 className="text-base font-bold text-[var(--text)]">
              Запрос коммерческого предложения (RFQ)
            </h2>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              {supplier.company_name} ({supplier.domain}) - уточняем только недостающие условия
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Закрыть окно RFQ"
            className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4 text-xs">
          {/* Channel switch & Regenerate */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex rounded-lg border border-[var(--card-border)] bg-[var(--surface)] p-1">
              <button
                type="button"
                onClick={() => handleChannelChange("telegram")}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-semibold transition ${
                  channel === "telegram"
                    ? "bg-[var(--card-bg)] text-[var(--text)] shadow-xs"
                    : "text-[var(--text-muted)] hover:text-[var(--text)]"
                }`}
              >
                <MessageSquare className="h-3.5 w-3.5" />
                <span>Telegram / WhatsApp ({tgLinks.length + waLinks.length})</span>
              </button>
              <button
                type="button"
                onClick={() => handleChannelChange("email")}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-semibold transition ${
                  channel === "email"
                    ? "bg-[var(--card-bg)] text-[var(--text)] shadow-xs"
                    : "text-[var(--text-muted)] hover:text-[var(--text)]"
                }`}
              >
                <Mail className="h-3.5 w-3.5" />
                <span>Email ({supplier.emails.length})</span>
              </button>
            </div>

            <button
              type="button"
              disabled={loading}
              onClick={() => void runGenerate(supplier, channel, customReqInput)}
              className="rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-3 py-1.5 font-semibold text-[var(--text)] hover:bg-[var(--surface-hover)] disabled:opacity-50"
            >
              Перегенерировать
            </button>
          </div>

          {rfq && rfq.missing_fields.length > 0 ? (
            <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3">
              <div className="font-semibold text-[var(--text)]">
                Что не нашли на сайте и уточняем в письме:
              </div>
              <ul className="mt-1.5 list-inside list-disc space-y-0.5 text-[var(--text-muted)]">
                {rfq.missing_fields.map((f) => (
                  <li key={f}>{f}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {/* Structured RFQ parameters instead of placeholder text */}
          <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3.5">
            <div className="mb-2.5 flex items-center justify-between gap-2">
              <span className="font-semibold text-[var(--text)]">
                Параметры вашей закупки (подставляются в текст без [заглушек])
              </span>
              <button
                type="button"
                disabled={loading}
                onClick={() => void runGenerate(supplier, channel, customReqInput)}
                className="rounded-lg bg-[var(--primary)] px-3 py-1 font-semibold text-white transition hover:bg-[var(--primary-hover)] disabled:opacity-50"
              >
                Применить
              </button>
            </div>

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="rfq-company"
                  className="mb-1 block text-[11px] font-medium text-[var(--text-muted)]"
                >
                  Ваша компания / сеть
                </label>
                <input
                  id="rfq-company"
                  type="text"
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  placeholder="Напр.: Сеть доставки Сушкоф и Пицца"
                  className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="rfq-volume"
                  className="mb-1 block text-[11px] font-medium text-[var(--text-muted)]"
                >
                  Объём и периодичность
                </label>
                <input
                  id="rfq-volume"
                  type="text"
                  value={volumeFreq}
                  onChange={(e) => setVolumeFreq(e.target.value)}
                  placeholder="Напр.: 150 кг/мес, поставка 2 раза в неделю"
                  className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="rfq-address"
                  className="mb-1 block text-[11px] font-medium text-[var(--text-muted)]"
                >
                  Город / адрес доставки
                </label>
                <input
                  id="rfq-address"
                  type="text"
                  value={deliveryAddr}
                  onChange={(e) => setDeliveryAddr(e.target.value)}
                  placeholder={searchCity}
                  className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="rfq-extra"
                  className="mb-1 block text-[11px] font-medium text-[var(--text-muted)]"
                >
                  Доп. требования (через запятую)
                </label>
                <input
                  id="rfq-extra"
                  type="text"
                  value={customReqInput}
                  onChange={(e) => setCustomReqInput(e.target.value)}
                  placeholder="Напр.: отсрочка 14 дней, тестовая партия 20 кг"
                  className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:outline-none"
                />
              </div>
            </div>
          </div>

          {loading ? (
            <div className="flex items-center justify-center gap-2 py-10 text-[var(--text-muted)]">
              <Loader2 className="h-4 w-4 animate-spin text-[var(--primary)]" />
              <span>Составляем готовый запрос КП (Gemini 3.8 Flash)...</span>
            </div>
          ) : error ? (
            <div className="rounded-lg border border-[var(--badge-red-border)] bg-[var(--badge-red-bg)] p-3 text-[var(--c-red)]">
              {error}
            </div>
          ) : (
            <div className="space-y-3">
              {channel === "email" ? (
                <div>
                  <label
                    htmlFor="rfq-subject"
                    className="mb-1 block font-semibold text-[var(--text-muted)]"
                  >
                    Тема письма
                  </label>
                  <input
                    id="rfq-subject"
                    type="text"
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                    className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-3 py-2 text-xs text-[var(--text)] focus:border-[var(--primary)] focus:outline-none"
                  />
                </div>
              ) : null}

              <div>
                <label
                  htmlFor="rfq-message"
                  className="mb-1 block font-semibold text-[var(--text-muted)]"
                >
                  Текст сообщения (можно отредактировать перед отправкой)
                </label>
                <textarea
                  id="rfq-message"
                  rows={7}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] p-3 text-xs leading-relaxed text-[var(--text)] focus:border-[var(--primary)] focus:outline-none"
                />
              </div>
            </div>
          )}

          {/* Verified real contact selector */}
          <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3">
            <div className="mb-1.5 font-semibold text-[var(--text)]">
              Проверенные контакты поставщика:
            </div>
            {channel === "telegram" ? (
              supplier.messengers.length > 0 ? (
                <div className="space-y-1.5">
                  <div className="flex flex-wrap gap-1.5">
                    {supplier.messengers.map((m) => (
                      <button
                        key={m}
                        type="button"
                        onClick={() => setSelectedMessenger(m)}
                        className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                          activeMessengerUrl === m
                            ? "border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--c-link)]"
                            : "border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text-muted)] hover:text-[var(--text)]"
                        }`}
                      >
                        {messengerLabel(m)}
                      </button>
                    ))}
                  </div>
                  {parsedTg?.isBot ? (
                    <p className="text-[11px] text-[var(--c-amber)]">
                      Это Telegram-бот поставщика: при нажатии "Открыть в Telegram" текст скопируется в буфер, вставьте его в чат.
                    </p>
                  ) : null}
                </div>
              ) : (
                <div className="flex flex-wrap items-center gap-3 text-[var(--text-muted)]">
                  <span>Telegram / WhatsApp на сайте не найден.</span>
                  {supplier.phones[0] ? (
                    <a
                      href={telHref(supplier.phones[0])}
                      className="inline-flex items-center gap-1 font-semibold text-[var(--c-link)] hover:underline"
                    >
                      <Phone className="h-3 w-3" />
                      <span>{supplier.phones[0]}</span>
                    </a>
                  ) : null}
                  {supplier.emails[0] ? (
                    <button
                      type="button"
                      onClick={() => handleChannelChange("email")}
                      className="font-semibold text-[var(--c-link)] hover:underline"
                    >
                      Переключиться на Email ({supplier.emails[0]})
                    </button>
                  ) : null}
                </div>
              )
            ) : supplier.emails.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {supplier.emails.map((em) => (
                  <button
                    key={em}
                    type="button"
                    onClick={() => setSelectedEmail(em)}
                    className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                      activeEmailAddr === em
                        ? "border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--c-link)]"
                        : "border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text-muted)] hover:text-[var(--text)]"
                    }`}
                  >
                    {em}
                  </button>
                ))}
              </div>
            ) : (
              <div className="text-[var(--text-muted)]">
                Email не найден на сайте.{" "}
                {supplier.phones[0] ? (
                  <a
                    href={telHref(supplier.phones[0])}
                    className="font-semibold text-[var(--c-link)] hover:underline"
                  >
                    Позвонить: {supplier.phones[0]}
                  </a>
                ) : (
                  <a
                    href={supplier.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="font-semibold text-[var(--c-link)] hover:underline"
                  >
                    Открыть источник ({supplier.domain})
                  </a>
                )}
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--card-border)] px-5 py-3.5 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            {channel === "telegram" && parsedTg ? (
              <a
                href={parsedTg.prefilledUrl(message)}
                target="_blank"
                rel="noreferrer"
                onClick={() => void copyPayload()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 py-2 font-semibold text-white transition hover:bg-[var(--primary-hover)]"
              >
                <MessageSquare className="h-3.5 w-3.5" />
                <span>Открыть в Telegram (@{parsedTg.handle})</span>
                <ExternalLink className="h-3 w-3" />
              </a>
            ) : null}

            {channel === "telegram" && waSendUrl ? (
              <a
                href={waSendUrl}
                target="_blank"
                rel="noreferrer"
                onClick={() => void copyPayload()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 py-2 font-semibold text-white transition hover:bg-[var(--primary-hover)]"
              >
                <MessageSquare className="h-3.5 w-3.5" />
                <span>Открыть в WhatsApp</span>
                <ExternalLink className="h-3 w-3" />
              </a>
            ) : null}

            {channel === "email" && mailtoHref ? (
              <a
                href={mailtoHref}
                onClick={() => void copyPayload()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 py-2 font-semibold text-white transition hover:bg-[var(--primary-hover)]"
              >
                <Mail className="h-3.5 w-3.5" />
                <span>Открыть в почте ({activeEmailAddr})</span>
                <ExternalLink className="h-3 w-3" />
              </a>
            ) : null}

            <button
              type="button"
              disabled={!message || loading}
              onClick={() => void copyPayload()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-3 py-2 font-semibold text-[var(--text)] hover:bg-[var(--surface-hover)] disabled:opacity-50"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-[var(--c-green)]" />
                  <span>Скопировано</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" />
                  <span>Скопировать текст</span>
                </>
              )}
            </button>
          </div>

          <button
            type="button"
            disabled={loading}
            onClick={async () => {
              await onMarkRfqSent(supplier.id, "rfq_sent");
              onClose();
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--badge-sky-border)] bg-[var(--badge-sky-bg)] px-3.5 py-2 font-semibold text-[var(--c-sky)] hover:brightness-95 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Отметить "Запросили КП"</span>
          </button>
        </div>
      </div>
    </div>
  );
}
