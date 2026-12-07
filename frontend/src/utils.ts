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
  new: "bg-slate-100 text-slate-700 border-slate-200",
  shortlist: "bg-emerald-50 text-emerald-700 border-emerald-200",
  rfq_sent: "bg-sky-50 text-sky-700 border-sky-200",
  rejected: "bg-rose-50 text-rose-700 border-rose-200",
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
  if (low.includes("t.me/")) return `TG: ${url.replace(/^https?:\/\/(www\.)?t\.me\//i, "@")}`;
  if (low.includes("wa.me/") || low.includes("whatsapp")) return "WhatsApp";
  return url;
}
