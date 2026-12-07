import type { SupplierStatus, SupplierType } from "./types";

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

export function messengerLabel(url: string): string {
  const low = url.toLowerCase();
  if (low.includes("t.me/")) {
    return `TG: ${url.replace(/^https?:\/\/(www\.)?t\.me\//i, "@").split(/[?/]/)[0]}`;
  }
  if (low.includes("wa.me/") || low.includes("whatsapp")) return "WhatsApp";
  return url;
}

export interface ParsedTelegramLink {
  handle: string;
  isBot: boolean;
  openUrl: string;
  prefilledUrl: (text: string) => string;
}

export function parseTelegramLink(url: string): ParsedTelegramLink | null {
  const m = url.match(/t\.me\/([A-Za-z0-9_]+)/i);
  if (!m) return null;
  const handle = m[1];
  const isBot = handle.toLowerCase().endsWith("bot");
  const base = `https://t.me/${handle}`;
  return {
    handle,
    isBot,
    openUrl: base,
    prefilledUrl: (text: string) =>
      isBot ? base : `${base}?text=${encodeURIComponent(text.slice(0, 1200))}`,
  };
}

export function buildWhatsAppSendUrl(url: string, text: string): string | null {
  const m = url.match(/wa\.me\/(\d{7,15})/i);
  if (!m) return null;
  return `https://wa.me/${m[1]}?text=${encodeURIComponent(text.slice(0, 1200))}`;
}

export function buildMailtoUrl(email: string, subject: string, body: string): string {
  const params = new URLSearchParams();
  if (subject) params.set("subject", subject);
  if (body) params.set("body", body);
  return `mailto:${email}?${params.toString()}`;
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
