import type { ScoreComponent, SupplierCard } from "./types";
import {
  SUPPLIER_TYPE_LABELS,
  formatAgeYears,
  getTelegramContactInfo,
  hasDirectMessengerContact,
  isWhatsAppUrl,
  truncateText,
} from "./utils";

export type DecisionPriority = "balanced" | "reliability" | "moq_price" | "fast_start";

export interface BuyerPrefs {
  onlyEgrul: boolean;
  onlyDirectMessenger: boolean;
  needDocs: boolean;
  needSmallMoq: boolean;
}

export const DEFAULT_BUYER_PREFS: BuyerPrefs = {
  onlyEgrul: false,
  onlyDirectMessenger: false,
  needDocs: false,
  needSmallMoq: false,
};

export const PRIORITY_OPTIONS: {
  key: DecisionPriority;
  label: string;
  shortDesc: string;
  weights: Record<string, number>;
}[] = [
  {
    key: "balanced",
    label: "Сбалансированный",
    shortDesc: "Базовые веса: профиль, регион, контакты, условия, ЕГРЮЛ",
    weights: {
      relevance_and_type: 20,
      region_match: 15,
      contacts: 20,
      commercial_terms: 25,
      compliance_and_legal: 20,
    },
  },
  {
    key: "reliability",
    label: "Надёжность и ЕГРЮЛ",
    shortDesc: "Упор на проверенное юрлицо, стаж, рейтинг и документы",
    weights: {
      relevance_and_type: 15,
      region_match: 10,
      contacts: 15,
      commercial_terms: 20,
      compliance_and_legal: 40,
    },
  },
  {
    key: "moq_price",
    label: "Цена и MOQ",
    shortDesc: "Максимум баллов за открытую цену, минимальный заказ и доставку",
    weights: {
      relevance_and_type: 15,
      region_match: 10,
      contacts: 15,
      commercial_terms: 45,
      compliance_and_legal: 15,
    },
  },
  {
    key: "fast_start",
    label: "Быстрый контакт",
    shortDesc: "Упор на прямые контакты (личный TG/WA/тел.) и локальный регион",
    weights: {
      relevance_and_type: 15,
      region_match: 25,
      contacts: 35,
      commercial_terms: 15,
      compliance_and_legal: 10,
    },
  },
];

export interface EvaluatedSupplier {
  supplier: SupplierCard;
  score: number;
  components: ScoreComponent[];
  matchesPrefs: boolean;
  prefGaps: string[];
}

export interface DecisionRecommendation {
  primary: {
    item: EvaluatedSupplier;
    reasons: string[];
    verifyNext: string;
  } | null;
  backup: {
    item: EvaluatedSupplier;
    reason: string;
  } | null;
  totalCount: number;
  matchedCount: number;
}

export function getPriorityMeta(priority: DecisionPriority) {
  return PRIORITY_OPTIONS.find((p) => p.key === priority) || PRIORITY_OPTIONS[0];
}

export function evaluateSupplierWithPriority(
  supplier: SupplierCard,
  priority: DecisionPriority,
  prefs: BuyerPrefs,
): EvaluatedSupplier {
  const meta = getPriorityMeta(priority);
  const rawComponents = supplier.score_breakdown.components;
  const rawSum = rawComponents.reduce((acc, c) => acc + c.points, 0);
  const penalty = Math.max(0, rawSum - supplier.score);

  const components: ScoreComponent[] =
    priority === "balanced"
      ? rawComponents
      : rawComponents.map((c) => {
          const targetMax = meta.weights[c.key] ?? c.max_points;
          const ratio = c.max_points > 0 ? c.points / c.max_points : 0;
          return {
            ...c,
            points: Math.round(ratio * targetMax),
            max_points: targetMax,
          };
        });

  const weightedSum = components.reduce((acc, c) => acc + c.points, 0);
  const score = Math.max(0, Math.min(100, weightedSum - penalty));

  const prefGaps: string[] = [];
  if (prefs.onlyEgrul && (!supplier.dadata || supplier.dadata.status !== "ACTIVE")) {
    prefGaps.push("нет действующего ЕГРЮЛ");
  }
  if (prefs.onlyDirectMessenger && !hasDirectMessengerContact(supplier)) {
    prefGaps.push("нет личного Telegram или WhatsApp");
  }
  if (prefs.needDocs && supplier.certificates_and_compliance.length === 0) {
    prefGaps.push("не указаны сертификаты/Меркурий/ЭДО");
  }
  if (prefs.needSmallMoq && !supplier.min_order) {
    prefGaps.push("не указан минимальный заказ (MOQ)");
  }

  return {
    supplier,
    score,
    components,
    matchesPrefs: prefGaps.length === 0,
    prefGaps,
  };
}

function buildReasonsForSupplier(s: SupplierCard): string[] {
  const reasons: string[] = [];
  const typeLabel = SUPPLIER_TYPE_LABELS[s.supplier_type];
  if (s.dadata?.status === "ACTIVE") {
    const age =
      s.dadata.age_years !== null ? `, ${formatAgeYears(s.dadata.age_years)} на рынке` : "";
    reasons.push(
      `Действующее юрлицо (ИНН ${s.dadata.inn}${age}) · ${typeLabel.toLowerCase()}`,
    );
  } else {
    reasons.push(`Профиль: ${typeLabel}${s.source_label ? ` (${s.source_label})` : ""}`);
  }

  const terms: string[] = [];
  if (s.min_order) terms.push(`MOQ: ${truncateText(s.min_order, 44)}`);
  if (s.price_info) terms.push(`цена: ${truncateText(s.price_info, 36)}`);
  if (s.delivery_terms && terms.length < 2) {
    terms.push(`доставка: ${truncateText(s.delivery_terms, 64)}`);
  }
  if (terms.length > 0) {
    reasons.push(terms.join(" · "));
  }

  const contacts: string[] = [];
  for (const m of s.messengers) {
    if (isWhatsAppUrl(m)) {
      contacts.push("WhatsApp");
      break;
    }
    const tg = getTelegramContactInfo(m, s.telegram_contacts);
    if (tg?.canDm) {
      contacts.push(`${tg.kindLabel} (@${tg.handle})`);
      break;
    }
  }
  if (s.phones.length > 0) contacts.push(s.phones[0]);
  if (s.emails.length > 0) contacts.push(s.emails[0]);
  if (contacts.length > 0) {
    reasons.push(`Связь: ${contacts.slice(0, 3).join(", ")}`);
  }

  return reasons.slice(0, 3);
}

function buildVerifyNext(s: SupplierCard): string {
  const missing: string[] = [];
  if (!s.price_info || s.price_info.toLowerCase().includes("по запросу")) {
    missing.push("актуальный прайс");
  }
  if (!s.min_order) missing.push("MOQ");
  if (!s.delivery_terms) missing.push("график доставки");
  if (s.certificates_and_compliance.length === 0) missing.push("сертификаты/ЭДО");
  if (!s.inn && !s.dadata) missing.push("ИНН");
  if (missing.length === 0) {
    return "Все ключевые условия подтверждены - можно запрашивать наличие и тестовую отгрузку";
  }
  return `Уточнить в КП: ${missing.slice(0, 3).join(", ")}`;
}

export function buildDecisionRecommendation(
  evaluated: EvaluatedSupplier[],
): DecisionRecommendation {
  const nonRejected = evaluated.filter((item) => item.supplier.status !== "rejected");
  const eligible = nonRejected.filter((item) => item.matchesPrefs);
  const pool = eligible.length > 0 ? eligible : nonRejected;

  const sorted = [...pool].sort((a, b) => {
    if (b.score !== a.score) return b.score - a.score;
    const ca = a.supplier.phones.length + a.supplier.emails.length + a.supplier.messengers.length;
    const cb = b.supplier.phones.length + b.supplier.emails.length + b.supplier.messengers.length;
    return cb - ca;
  });

  const top1 = sorted[0] || null;
  const top2 = sorted[1] || null;

  return {
    primary: top1
      ? {
          item: top1,
          reasons: buildReasonsForSupplier(top1.supplier),
          verifyNext: buildVerifyNext(top1.supplier),
        }
      : null,
    backup: top2
      ? {
          item: top2,
          reason:
            buildReasonsForSupplier(top2.supplier)[0] ||
            `${SUPPLIER_TYPE_LABELS[top2.supplier.supplier_type]} (${top2.score}/100)`,
        }
      : null,
    totalCount: nonRejected.length,
    matchedCount: eligible.length,
  };
}
