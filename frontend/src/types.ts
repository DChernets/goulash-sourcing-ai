export type SupplierType =
  | "manufacturer"
  | "distributor"
  | "wholesaler"
  | "b2b_catalog"
  | "retail"
  | "other";

export type SupplierStatus = "new" | "rfq_sent" | "shortlist" | "rejected";
export type SourceType = "web" | "maps" | "b2b" | "sensor" | "twogis";
export type SearchStatus = "pending" | "running" | "completed" | "failed";
export type TelegramEntityKind = "person" | "bot" | "channel" | "group" | "unknown";
export type ReviewSentiment = "positive" | "mixed" | "negative" | "not_found";

export interface ReviewSource {
  title: string;
  url: string;
}

export interface ReviewSnippet {
  platform: string;
  author: string | null;
  date: string | null;
  rating: number | null;
  quote: string;
  url: string | null;
}

export interface SupplierReputation {
  sentiment: ReviewSentiment;
  rating_estimate: number | null;
  summary: string;
  pros: string[];
  cons: string[];
  snippets?: ReviewSnippet[];
  sources: ReviewSource[];
  checked_at: string;
}

export interface CitySuggestion {
  city: string;
  region: string;
}

export interface VerifiedTelegramContact {
  url: string;
  handle: string;
  kind: TelegramEntityKind;
  title: string | null;
  can_dm: boolean;
}

export interface HealthResponse {
  status: string;
  version?: string;
  dadata_configured: boolean;
  gemini_configured: boolean;
  maps_configured?: boolean;
  b2b_configured?: boolean;
  sensor_configured: boolean;
  twogis_configured?: boolean;
  models: {
    discovery: string;
    extract: string;
    decision: string;
  };
}

export interface EvidenceQuote {
  field: string;
  quote: string;
  source_url: string;
  verified: boolean;
}

export interface DaDataProfile {
  inn: string;
  ogrn: string | null;
  kpp: string | null;
  short_name: string | null;
  full_name: string | null;
  status: string | null;
  registration_date: string | null;
  age_years: number | null;
  okved: string | null;
  okved_name: string | null;
  address: string | null;
  management_name: string | null;
  management_post: string | null;
  match_method: string;
}

export interface ScoreComponent {
  key: string;
  label: string;
  points: number;
  max_points: number;
  reason: string;
}

export interface ScoreBreakdown {
  total: number;
  components: ScoreComponent[];
  risk_flags: string[];
  region_match?: "local" | "federal" | "unknown";
}

export interface SupplierCard {
  id: string;
  search_id: string;
  source_type: SourceType;
  source_label: string;
  source_url: string;
  domain: string;
  company_name: string;
  legal_name: string | null;
  inn: string | null;
  supplier_type: SupplierType;
  city_or_regions: string[];
  phones: string[];
  emails: string[];
  messengers: string[];
  telegram_contacts?: VerifiedTelegramContact[];
  min_order: string | null;
  price_info: string | null;
  delivery_terms: string | null;
  certificates_and_compliance: string[];
  product_assortment_summary: string;
  evidence_quotes: EvidenceQuote[];
  dadata: DaDataProfile | null;
  score: number;
  score_breakdown: ScoreBreakdown;
  status: SupplierStatus;
  notes: string;
  scraped_at: string;
  is_stale: boolean;
  fetch_status: string;
  subpages_crawled: number;
  rating?: number | null;
  reviews_count?: number | null;
  address?: string | null;
  maps_url?: string | null;
  reputation?: SupplierReputation | null;
}

export interface SupplierCompareNote {
  supplier_id: string;
  company_name: string;
  strengths: string[];
  gaps: string[];
  best_for: string;
}

export interface CompareResponse {
  id: string;
  search_id: string;
  supplier_ids: string[];
  recommended_supplier_id: string;
  recommendation_headline: string;
  recommendation_reasoning: string;
  per_supplier_notes: SupplierCompareNote[];
  checklist_before_order: string[];
  created_at: string;
}

export interface SearchSummary {
  id: string;
  category: string;
  city: string;
  requirements: string[];
  sources: SourceType[];
  status: SearchStatus;
  error_message: string | null;
  stats: Record<string, unknown>;
  suppliers_count: number;
  top_score: number | null;
  is_preset: boolean;
  created_at: string;
  completed_at: string | null;
}

export interface SearchDetail {
  id: string;
  category: string;
  city: string;
  requirements: string[];
  sources: SourceType[];
  status: SearchStatus;
  error_message: string | null;
  stats: Record<string, unknown>;
  is_preset: boolean;
  created_at: string;
  completed_at: string | null;
  suppliers: SupplierCard[];
  comparisons: CompareResponse[];
}

export interface ProgressEvent {
  event:
    | "discovery_started"
    | "discovery_done"
    | "site_progress"
    | "supplier_ready"
    | "dadata_done"
    | "complete"
    | "error";
  search_id: string;
  message: string;
  data: Record<string, unknown>;
  timestamp: string;
}

export interface RfqResponse {
  supplier_id: string;
  channel: "telegram" | "email";
  subject: string | null;
  message: string;
  missing_fields: string[];
}

export interface AuthUser {
  id: string;
  username: string;
  display_name: string;
  is_admin: boolean;
  is_demo: boolean;
}

export interface AuthMeResponse {
  authenticated: boolean;
  user: AuthUser | null;
  demo_enabled: boolean;
  min_password_len: number;
}

export interface AdminUserItem extends AuthUser {
  is_active: boolean;
  searches_count: number;
  created_at: string;
}
