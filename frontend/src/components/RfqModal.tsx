import {
  AlertCircle,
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
  buildGmailUrl,
  buildMailtoUrl,
  buildWhatsAppSendUrl,
  buildYandexMailUrl,
  formatDisplayDomain,
  getTelegramContactInfo,
  hasDirectMessengerContact,
  isWhatsAppUrl,
  messengerLabel,
  pickPreferredMessenger,
  telHref,
} from "../utils";
import { CityAutocomplete } from "./CityAutocomplete";

const RFQ_PROFILE_STORAGE_PREFIX = "goulash_rfq_profile";

interface RfqProfile {
  companyName: string;
  volumeAndFrequency: string;
  deliveryAddress: string;
}

function profileStorageKey(userId: string): string {
  return `${RFQ_PROFILE_STORAGE_PREFIX}:${userId || "anon"}`;
}

function loadSavedProfile(userId: string, defaultCity: string): RfqProfile {
  try {
    const raw = localStorage.getItem(profileStorageKey(userId));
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
  userId: string;
  searchCity: string;
  defaultRequirements: string[];
  onClose: () => void;
  onMarkRfqSent: (supplierId: string, status: SupplierStatus) => Promise<void>;
}

export function RfqModal({
  supplier,
  userId,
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
  const [copiedEmail, setCopiedEmail] = useState(false);

  const persistProfile = (next: RfqProfile) => {
    try {
      localStorage.setItem(profileStorageKey(userId), JSON.stringify(next));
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
    const saved = loadSavedProfile(userId, searchCity);
    setCompanyName(saved.companyName);
    setVolumeFreq(saved.volumeAndFrequency);
    setDeliveryAddr(saved.deliveryAddress || searchCity);
    setCustomReqInput(defaultRequirements.join(", "));
    setSelectedMessenger(pickPreferredMessenger(supplier));
    setSelectedEmail(supplier.emails[0] || "");

    const hasDirectDm = hasDirectMessengerContact(supplier);
    const initialChannel: "telegram" | "email" =
      hasDirectDm || supplier.emails.length === 0 ? "telegram" : "email";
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

  const copyEmailAddr = async (addr: string) => {
    try {
      await navigator.clipboard.writeText(addr);
      setCopiedEmail(true);
      window.setTimeout(() => setCopiedEmail(false), 1800);
    } catch {
      // Ignore clipboard failure
    }
  };

  const handleChannelChange = (nextChannel: "telegram" | "email") => {
    setChannel(nextChannel);
    void runGenerate(supplier, nextChannel, customReqInput);
  };

  const activeMessengerUrl = selectedMessenger || pickPreferredMessenger(supplier);
  const activeEmailAddr = selectedEmail || supplier.emails[0] || "";

  const parsedTg = activeMessengerUrl
    ? getTelegramContactInfo(activeMessengerUrl, supplier.telegram_contacts)
    : null;
  const waSendUrl =
    activeMessengerUrl && isWhatsAppUrl(activeMessengerUrl)
      ? buildWhatsAppSendUrl(activeMessengerUrl, message)
      : null;
  const mailtoHref = activeEmailAddr ? buildMailtoUrl(activeEmailAddr, subject, message) : null;
  const yandexMailHref = activeEmailAddr
    ? buildYandexMailUrl(activeEmailAddr, subject, message)
    : null;
  const gmailHref = activeEmailAddr ? buildGmailUrl(activeEmailAddr, subject, message) : null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[var(--overlay)] p-4"
      onClick={onClose}
    >
      <div
        className="flex max-h-[92vh] w-full max-w-2xl flex-col rounded-2xl border border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text)] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-[var(--card-border)] px-5 py-3.5">
          <div>
            <h2 className="text-base font-bold text-[var(--text)]">Запрос КП (RFQ)</h2>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              {supplier.company_name} · {formatDisplayDomain(supplier.domain)}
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
          {/* Channel switch & missing summary */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex rounded-lg bg-[var(--surface)] p-1">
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
                <span>Мессенджеры ({supplier.messengers.length})</span>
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
              className="rounded-lg px-2.5 py-1.5 font-medium text-[var(--text-muted)] hover:bg-[var(--veil)] hover:text-[var(--text)] disabled:opacity-50"
            >
              Перегенерировать
            </button>
          </div>

          {rfq && rfq.missing_fields.length > 0 ? (
            <div className="text-xs text-[var(--text-muted)]">
              <span className="font-semibold text-[var(--text)]">Уточняем:</span>{" "}
              {rfq.missing_fields.join(" · ")}
            </div>
          ) : null}

          {/* Clean grouped parameters without nested card boxes */}
          <div className="space-y-2.5 border-t border-[var(--card-border)] pt-3">
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-[var(--text)]">Параметры вашей закупки</span>
              <button
                type="button"
                disabled={loading}
                onClick={() => void runGenerate(supplier, channel, customReqInput)}
                className="rounded-md bg-[var(--primary-soft)] px-2.5 py-1 font-semibold text-[var(--c-link)] transition hover:brightness-95 disabled:opacity-50"
              >
                Обновить текст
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
                  className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 py-1.5 text-xs text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:bg-[var(--card-bg)] focus:outline-none"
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
                  placeholder="Напр.: 150 кг/мес, 2 раза в неделю"
                  className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 py-1.5 text-xs text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:bg-[var(--card-bg)] focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="rfq-address"
                  className="mb-1 block text-[11px] font-medium text-[var(--text-muted)]"
                >
                  Город / адрес доставки
                </label>
                <CityAutocomplete
                  id="rfq-address"
                  value={deliveryAddr}
                  onChange={setDeliveryAddr}
                  placeholder={searchCity}
                  withIcon={false}
                  inputClassName="!py-1.5 !text-xs"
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
                  className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 py-1.5 text-xs text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:bg-[var(--card-bg)] focus:outline-none"
                />
              </div>
            </div>
          </div>

          {loading ? (
            <div className="flex items-center justify-center gap-2 py-8 text-[var(--text-muted)]">
              <Loader2 className="h-4 w-4 animate-spin text-[var(--primary)]" />
              <span>Готовим запрос КП...</span>
            </div>
          ) : error ? (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--badge-red-border)] bg-[var(--badge-red-bg)] p-3 text-[var(--c-red)]">
              <span>{error}</span>
              <button
                type="button"
                onClick={() => void runGenerate(supplier, channel, customReqInput)}
                className="rounded-lg border border-[var(--badge-red-border)] bg-[var(--card-bg)] px-3 py-1 text-xs font-semibold text-[var(--text)] hover:bg-[var(--surface-hover)]"
              >
                Повторить
              </button>
            </div>
          ) : (
            <div className="space-y-2.5 border-t border-[var(--card-border)] pt-3">
              {channel === "email" ? (
                <div>
                  <label
                    htmlFor="rfq-subject"
                    className="mb-1 block text-[11px] font-medium text-[var(--text-muted)]"
                  >
                    Тема письма
                  </label>
                  <input
                    id="rfq-subject"
                    type="text"
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                    className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-3 py-1.5 text-xs text-[var(--text)] focus:border-[var(--primary)] focus:bg-[var(--card-bg)] focus:outline-none"
                  />
                </div>
              ) : null}

              <div>
                <label
                  htmlFor="rfq-message"
                  className="mb-1 block text-[11px] font-medium text-[var(--text-muted)]"
                >
                  Текст сообщения
                </label>
                <textarea
                  id="rfq-message"
                  rows={6}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] p-3 text-xs leading-relaxed text-[var(--text)] focus:border-[var(--primary)] focus:bg-[var(--card-bg)] focus:outline-none"
                />
              </div>
            </div>
          )}

          {/* Recipient & Entity Verification Status */}
          <div className="space-y-2 border-t border-[var(--card-border)] pt-3">
            <div className="font-semibold text-[var(--text)]">Кому отправляем:</div>

            {channel === "telegram" ? (
              supplier.messengers.length > 0 ? (
                <div className="space-y-2">
                  <div className="flex flex-wrap gap-1.5">
                    {supplier.messengers.map((m) => {
                      const info = getTelegramContactInfo(m, supplier.telegram_contacts);
                      const isChannelOrGroup = info && !info.canDm;
                      return (
                        <button
                          key={m}
                          type="button"
                          onClick={() => setSelectedMessenger(m)}
                          title={info?.title || undefined}
                          className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                            activeMessengerUrl === m
                              ? "border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--c-link)]"
                              : "border-[var(--card-border)] bg-[var(--surface)] text-[var(--text-muted)] hover:text-[var(--text)]"
                          }`}
                        >
                          <span
                            className={`h-1.5 w-1.5 rounded-full ${
                              isChannelOrGroup ? "bg-[var(--c-amber)]" : "bg-[var(--c-green)]"
                            }`}
                          />
                          <span>{messengerLabel(m, supplier.telegram_contacts, true)}</span>
                        </button>
                      );
                    })}
                  </div>

                  {parsedTg && !parsedTg.canDm ? (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--badge-amber-border)] bg-[var(--badge-amber-bg)] p-2.5 text-[var(--c-amber)]">
                      <div className="flex items-start gap-2">
                        <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span>
                          @{parsedTg.handle}
                          {parsedTg.title ? ` (${parsedTg.title})` : ""} - это{" "}
                          {parsedTg.kind === "group" ? "группа/чат" : "публичный канал"}, написать
                          лично в него нельзя.
                        </span>
                      </div>
                      {activeEmailAddr ? (
                        <button
                          type="button"
                          onClick={() => handleChannelChange("email")}
                          className="rounded-md bg-[var(--primary)] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[var(--primary-hover)]"
                        >
                          Отправить на {activeEmailAddr}
                        </button>
                      ) : supplier.phones[0] ? (
                        <a
                          href={telHref(supplier.phones[0])}
                          className="inline-flex items-center gap-1 font-semibold underline"
                        >
                          <Phone className="h-3 w-3" />
                          <span>Позвонить {supplier.phones[0]}</span>
                        </a>
                      ) : null}
                    </div>
                  ) : parsedTg?.kind === "bot" ? (
                    <p className="text-[11px] text-[var(--text-muted)]">
                      Это Telegram-бот: при открытии текст скопируется в буфер - вставьте его в чат
                      с ботом.
                    </p>
                  ) : parsedTg?.kind === "person" ? (
                    <p className="text-[11px] text-[var(--c-green)]">
                      Личный аккаунт{parsedTg.title ? ` (${parsedTg.title})` : ""} - можно написать
                      напрямую с готовым текстом.
                    </p>
                  ) : null}
                </div>
              ) : (
                <div className="flex flex-wrap items-center gap-3 text-[var(--text-muted)]">
                  <span>Личный Telegram/WhatsApp на сайте не найден.</span>
                  {activeEmailAddr ? (
                    <button
                      type="button"
                      onClick={() => handleChannelChange("email")}
                      className="font-semibold text-[var(--c-link)] hover:underline"
                    >
                      Переключиться на Email ({activeEmailAddr})
                    </button>
                  ) : null}
                  {supplier.phones[0] ? (
                    <a
                      href={telHref(supplier.phones[0])}
                      className="inline-flex items-center gap-1 font-semibold text-[var(--c-link)] hover:underline"
                    >
                      <Phone className="h-3 w-3" />
                      <span>{supplier.phones[0]}</span>
                    </a>
                  ) : null}
                </div>
              )
            ) : supplier.emails.length > 0 ? (
              <div className="flex flex-wrap items-center gap-1.5">
                {supplier.emails.map((em) => (
                  <button
                    key={em}
                    type="button"
                    onClick={() => setSelectedEmail(em)}
                    className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                      activeEmailAddr === em
                        ? "border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--c-link)]"
                        : "border-[var(--card-border)] bg-[var(--surface)] text-[var(--text-muted)] hover:text-[var(--text)]"
                    }`}
                  >
                    {em}
                  </button>
                ))}
                {activeEmailAddr ? (
                  <button
                    type="button"
                    onClick={() => void copyEmailAddr(activeEmailAddr)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-2 py-1 text-[11px] font-medium text-[var(--text-muted)] hover:text-[var(--text)]"
                    title="Скопировать адрес получателя"
                  >
                    {copiedEmail ? (
                      <>
                        <Check className="h-3 w-3 text-[var(--c-green)]" />
                        <span className="text-[var(--c-green)]">Email скопирован</span>
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3" />
                        <span>Копировать email</span>
                      </>
                    )}
                  </button>
                ) : null}
              </div>
            ) : (
              <div className="flex flex-wrap items-center gap-3 text-[var(--text-muted)]">
                <span>Email на сайте не найден.</span>
                {supplier.phones[0] ? (
                  <a
                    href={telHref(supplier.phones[0])}
                    className="inline-flex items-center gap-1 font-semibold text-[var(--c-link)] hover:underline"
                  >
                    <Phone className="h-3 w-3" />
                    <span>Позвонить: {supplier.phones[0]}</span>
                  </a>
                ) : (
                  <a
                    href={supplier.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="font-semibold text-[var(--c-link)] hover:underline"
                  >
                    Открыть сайт ({formatDisplayDomain(supplier.domain)})
                  </a>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Clean 1-row footer */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--card-border)] px-5 py-3 text-xs">
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={!message || loading}
              onClick={() => void copyPayload()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-3 py-1.5 font-medium text-[var(--text)] hover:bg-[var(--surface-hover)] disabled:opacity-50"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-[var(--c-green)]" />
                  <span>Скопировано</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" />
                  <span>Скопировать</span>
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
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-medium text-[var(--text-muted)] hover:bg-[var(--veil)] hover:text-[var(--text)] disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" />
              <span>Отметить "Запросили КП"</span>
            </button>
          </div>

          <div className="flex items-center gap-2">
            {channel === "telegram" && parsedTg && parsedTg.canDm ? (
              <a
                href={parsedTg.prefilledUrl(message)}
                target="_blank"
                rel="noreferrer"
                onClick={() => void copyPayload()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 py-2 font-semibold text-white transition hover:bg-[var(--primary-hover)]"
              >
                <MessageSquare className="h-3.5 w-3.5" />
                <span>
                  {parsedTg.kind === "bot"
                    ? `Открыть бота (@${parsedTg.handle})`
                    : `Написать в Telegram (@${parsedTg.handle})`}
                </span>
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
                <span>Написать в WhatsApp</span>
                <ExternalLink className="h-3 w-3" />
              </a>
            ) : null}

            {channel === "email" && mailtoHref ? (
              <div className="flex flex-wrap items-center gap-1.5">
                {yandexMailHref ? (
                  <a
                    href={yandexMailHref}
                    target="_blank"
                    rel="noreferrer"
                    onClick={() => void copyPayload()}
                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-2.5 py-2 font-medium text-[var(--text)] transition hover:bg-[var(--surface-hover)]"
                    title="Открыть черновик в Яндекс.Почте"
                  >
                    <span>Яндекс.Почта</span>
                    <ExternalLink className="h-3 w-3" />
                  </a>
                ) : null}
                {gmailHref ? (
                  <a
                    href={gmailHref}
                    target="_blank"
                    rel="noreferrer"
                    onClick={() => void copyPayload()}
                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-2.5 py-2 font-medium text-[var(--text)] transition hover:bg-[var(--surface-hover)]"
                    title="Открыть черновик в Gmail"
                  >
                    <span>Gmail</span>
                    <ExternalLink className="h-3 w-3" />
                  </a>
                ) : null}
                <a
                  href={mailtoHref}
                  onClick={() => void copyPayload()}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 py-2 font-semibold text-white transition hover:bg-[var(--primary-hover)]"
                >
                  <Mail className="h-3.5 w-3.5" />
                  <span>Почтовый клиент</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
