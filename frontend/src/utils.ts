import type {
  SupplierCard,
  SupplierStatus,
  SupplierType,
  TelegramEntityKind,
  VerifiedTelegramContact,
} from "./types";

export const SUPPLIER_TYPE_LABELS: Record<SupplierType, string> = {
  manufacturer: "Производитель",
  distributor: "Дистрибьютор",
  wholesaler: "Оптовый поставщик",
  b2b_catalog: "B2B-каталог",
  retail: "Розница",
  other: "Поставщик",
};

export const STATUS_LABELS: Record<SupplierStatus, string> = {
  new: "Новый",
  shortlist: "В шортлисте",
  rfq_sent: "Запросили КП",
  rejected: "Отказ",
};

export const STATUS_STYLES: Record<SupplierStatus, string> = {
  new: "bg-[var(--surface)] text-[var(--text-muted)] border-[var(--card-border)]",
  shortlist: "bg-[var(--badge-green-bg)] text-[var(--c-green)] border-[var(--badge-green-border)]",
  rfq_sent: "bg-[var(--badge-sky-bg)] text-[var(--c-sky)] border-[var(--badge-sky-border)]",
  rejected: "bg-[var(--badge-red-bg)] text-[var(--c-red)] border-[var(--badge-red-border)]",
};

export const DADATA_STATUS_LABELS: Record<string, string> = {
  ACTIVE: "Действует",
  LIQUIDATING: "Ликвидация",
  LIQUIDATED: "Ликвидировано",
  BANKRUPT: "Банкротство",
  REORGANIZING: "Реорганизация",
};

export const FIELD_LABELS: Record<string, string> = {
  inn: "ИНН",
  legal_name: "Юрлицо",
  min_order: "Мин. заказ (MOQ)",
  price_info: "Цена / прайс",
  delivery_terms: "Доставка",
  certificates_and_compliance: "Сертификаты / ЭДО",
  certificates: "Сертификаты / ЭДО",
};

export function cleanRepeatedWords(text: string): string {
  return text.replace(/\b([А-Яа-яЁёA-Za-z]{3,})\s+\1\b/gi, "$1");
}

function punycodeLabelToUnicode(label: string): string {
  if (!label.toLowerCase().startsWith("xn--")) return label;
  const input = label.slice(4);
  const output: number[] = [];
  const delim = input.lastIndexOf("-");
  let pos = 0;
  if (delim > 0) {
    for (let j = 0; j < delim; j++) {
      output.push(input.charCodeAt(j));
    }
    pos = delim + 1;
  }

  let n = 128;
  let i = 0;
  let bias = 72;

  const adapt = (deltaInput: number, numPoints: number, firstTime: boolean): number => {
    let delta = firstTime ? Math.floor(deltaInput / 700) : deltaInput >> 1;
    delta += Math.floor(delta / numPoints);
    let k = 0;
    while (delta > ((36 - 1) * 26) >> 1) {
      delta = Math.floor(delta / 35);
      k += 36;
    }
    return k + Math.floor((36 * delta) / (delta + 38));
  };

  try {
    while (pos < input.length) {
      const oldi = i;
      let w = 1;
      for (let k = 36; ; k += 36) {
        if (pos >= input.length) return label;
        const cp = input.charCodeAt(pos++);
        const digit =
          cp >= 48 && cp <= 57
            ? cp - 48 + 26
            : cp >= 65 && cp <= 90
              ? cp - 65
              : cp >= 97 && cp <= 122
                ? cp - 97
                : 36;
        if (digit >= 36) return label;
        i += digit * w;
        const t = k <= bias ? 1 : k >= bias + 26 ? 26 : k - bias;
        if (digit < t) break;
        w *= 36 - t;
      }
      const nextLen = output.length + 1;
      bias = adapt(i - oldi, nextLen, oldi === 0);
      n += Math.floor(i / nextLen);
      i %= nextLen;
      output.splice(i, 0, n);
      i++;
    }
    return String.fromCodePoint(...output);
  } catch {
    return label;
  }
}

export function formatDisplayDomain(domain: string): string {
  if (!domain) return domain;
  return domain
    .split(".")
    .map((part) => punycodeLabelToUnicode(part))
    .join(".");
}

export function formatDisplayUrl(url: string): string {
  if (!url) return url;
  try {
    const parsed = new URL(url);
    const decodedHost = formatDisplayDomain(parsed.hostname);
    let decodedTail = `${parsed.pathname}${parsed.search}`;
    try {
      decodedTail = decodeURIComponent(decodedTail);
    } catch {
      // Keep raw tail if incomplete percent-encoding
    }
    const cleanTail = decodedTail === "/" ? "" : decodedTail;
    return `${parsed.protocol}//${decodedHost}${cleanTail}`;
  } catch {
    return url;
  }
}

export function unwrapExternalUrl(url: string): string {
  if (!url) return url;
  try {
    const parsed = new URL(url);
    if (parsed.hostname.includes("2gis.ru") && parsed.pathname.startsWith("/museum")) {
      const ret = parsed.searchParams.get("return_url");
      if (ret && (ret.startsWith("http://") || ret.startsWith("https://"))) {
        return ret;
      }
    }
  } catch {
    // Keep original URL on parse failure
  }
  return url;
}

export function truncateText(text: string, maxLen = 88): string {
  const clean = cleanRepeatedWords(text).replace(/\s+/g, " ").trim();
  if (clean.length <= maxLen) return clean;
  return `${clean.slice(0, maxLen - 1).trimEnd()}…`;
}

export function formatRuDate(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatAgeYears(years: number | null | undefined): string {
  if (years === null || years === undefined) return "";
  const whole = Math.floor(years);
  const mod10 = whole % 10;
  const mod100 = whole % 100;
  if (years < 1) return `${years} г.`;
  if (mod10 === 1 && mod100 !== 11) return `${years} год`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${years} года`;
  return `${years} лет`;
}

export function telHref(phone: string): string {
  const digits = phone.replace(/[^\d+]/g, "");
  return `tel:${digits}`;
}

export interface TelegramContactInfo {
  handle: string;
  kind: TelegramEntityKind;
  title: string | null;
  canDm: boolean;
  kindLabel: string;
  openUrl: string;
  prefilledUrl: (text: string) => string;
}

const TG_KIND_LABELS: Record<TelegramEntityKind, string> = {
  person: "Личный TG",
  bot: "Бот TG",
  channel: "Канал TG",
  group: "Группа TG",
  unknown: "TG",
};

export function getTelegramContactInfo(
  url: string,
  verifiedContacts?: VerifiedTelegramContact[],
): TelegramContactInfo | null {
  const m = url.match(/t\.me\/([A-Za-z0-9_]+)/i);
  if (!m) return null;
  const handle = m[1];
  const matched = verifiedContacts?.find(
    (c) => c.handle.toLowerCase() === handle.toLowerCase(),
  );
  const kind: TelegramEntityKind =
    matched?.kind || (handle.toLowerCase().endsWith("bot") ? "bot" : "unknown");
  const canDm = matched ? matched.can_dm : kind === "bot";
  const base = `https://t.me/${handle}`;

  return {
    handle,
    kind,
    title: matched?.title || null,
    canDm,
    kindLabel: TG_KIND_LABELS[kind],
    openUrl: base,
    prefilledUrl: (text: string) =>
      kind === "person" ? `${base}?text=${encodeURIComponent(text.slice(0, 1200))}` : base,
  };
}

export function isWhatsAppUrl(url: string): boolean {
  const low = url.toLowerCase();
  return low.includes("wa.me/") || low.includes("whatsapp");
}

export function extractWhatsAppPhone(url: string): string | null {
  const m = url.match(/wa\.me\/(\d{7,15})/i);
  if (m) return m[1];
  const qp = url.match(/[?&]phone=(\d{7,15})/i);
  if (qp) return qp[1];
  return null;
}

export function formatWhatsAppPhone(digits: string): string {
  if (digits.length === 11 && (digits.startsWith("7") || digits.startsWith("8"))) {
    return `+7 (${digits.slice(1, 4)}) ${digits.slice(4, 7)}-${digits.slice(7, 9)}-${digits.slice(9, 11)}`;
  }
  return `+${digits}`;
}

export function normalizeWhatsAppUrl(url: string, text?: string): string {
  const digits = extractWhatsAppPhone(url);
  if (!digits) return url;
  const base = `https://wa.me/${digits}`;
  if (text) {
    return `${base}?text=${encodeURIComponent(text.slice(0, 1200))}`;
  }
  return base;
}

export function getMessengerHref(
  url: string,
  verifiedContacts?: VerifiedTelegramContact[],
): string {
  if (isWhatsAppUrl(url)) {
    return normalizeWhatsAppUrl(url);
  }
  const tg = getTelegramContactInfo(url, verifiedContacts);
  if (tg) return tg.openUrl;
  return url;
}

export function messengerLabel(
  url: string,
  verifiedContacts?: VerifiedTelegramContact[],
  withWaNumber = false,
): string {
  const tg = getTelegramContactInfo(url, verifiedContacts);
  if (tg) {
    return `${tg.kindLabel}: @${tg.handle}`;
  }
  if (isWhatsAppUrl(url)) {
    const digits = extractWhatsAppPhone(url);
    return withWaNumber && digits ? `WhatsApp · ${formatWhatsAppPhone(digits)}` : "WhatsApp";
  }
  return url;
}

export function sortMessengersByReachability(
  messengers: string[],
  verifiedContacts?: VerifiedTelegramContact[],
): string[] {
  const scoreOf = (u: string): number => {
    const tg = getTelegramContactInfo(u, verifiedContacts);
    if (tg) {
      if (tg.kind === "person") return 4;
      if (tg.kind === "bot") return 2;
      if (tg.kind === "unknown") return 1;
      return 0;
    }
    if (isWhatsAppUrl(u)) return 3;
    return 1;
  };
  return [...messengers].sort((a, b) => scoreOf(b) - scoreOf(a));
}

export function hasDirectMessengerContact(supplier: SupplierCard): boolean {
  return supplier.messengers.some((m) => {
    if (isWhatsAppUrl(m)) return true;
    const tg = getTelegramContactInfo(m, supplier.telegram_contacts);
    return Boolean(tg && tg.canDm);
  });
}

export function pickPreferredMessenger(supplier: SupplierCard): string {
  return sortMessengersByReachability(supplier.messengers, supplier.telegram_contacts)[0] || "";
}

export function buildWhatsAppSendUrl(url: string, text: string): string | null {
  const digits = extractWhatsAppPhone(url);
  if (!digits) return null;
  return `https://wa.me/${digits}?text=${encodeURIComponent(text.slice(0, 1200))}`;
}

export function buildMailtoUrl(email: string, subject: string, body: string): string {
  const params = new URLSearchParams();
  if (subject) params.set("subject", subject);
  if (body) params.set("body", body);
  return `mailto:${email}?${params.toString()}`;
}

export function buildYandexMailUrl(email: string, subject: string, body: string): string {
  const params = new URLSearchParams();
  params.set("to", email);
  if (subject) params.set("subject", subject);
  if (body) params.set("body", body);
  return `https://mail.yandex.ru/compose?${params.toString()}`;
}

export function buildGmailUrl(email: string, subject: string, body: string): string {
  const params = new URLSearchParams({
    view: "cm",
    fs: "1",
    to: email,
  });
  if (subject) params.set("su", subject);
  if (body) params.set("body", body);
  return `https://mail.google.com/mail/?${params.toString()}`;
}

export function humanizeFetchError(fetchStatus: string, detail?: string): string {
  if (fetchStatus === "ssl_error") {
    return "Ошибка SSL-сертификата на сервере поставщика";
  }
  if (fetchStatus === "timeout") {
    return "Сайт не ответил вовремя (превышен таймаут)";
  }
  if (fetchStatus === "js_shell") {
    return "Страница загружается только в браузере (JS/SPA)";
  }
  if (fetchStatus === "bot_protected") {
    return "Сайт закрыт антибот-проверкой (DDoS-Guard / Cloudflare)";
  }
  if (fetchStatus === "http_error_403" || fetchStatus === "http_error_401") {
    return "Сайт отклонил автоматический запрос (HTTP 403)";
  }
  if (fetchStatus.startsWith("http_error_")) {
    const code = fetchStatus.replace("http_error_", "");
    return `Сайт вернул ошибку HTTP ${code}`;
  }
  return detail && !detail.includes("_ssl.c") && !detail.includes("HTML len=")
    ? detail
    : "Сайт недоступен при автоматическом обходе";
}
