import {
  Check,
  ChevronDown,
  PackageSearch,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import type { HealthResponse, SearchSummary, SourceType } from "../types";
import { CityAutocomplete } from "./CityAutocomplete";

const QUICK_REQUIREMENTS = [
  "доставка",
  "Меркурий",
  "ЭДО",
  "Честный ЗНАК",
  "мелкий опт",
  "отсрочка платежа",
];

interface SearchBarProps {
  searches: SearchSummary[];
  activeSearchId: string | null;
  isSearching: boolean;
  health: HealthResponse | null;
  draft?: { category: string; city: string; nonce: number } | null;
  onSubmitSearch: (payload: {
    category: string;
    city: string;
    requirements: string[];
    sources: SourceType[];
  }) => void;
  onSelectSearch: (searchId: string) => void;
}

export function SearchBar({
  searches,
  activeSearchId,
  isSearching,
  health,
  draft,
  onSubmitSearch,
  onSelectSearch,
}: SearchBarProps) {
  const [category, setCategory] = useState("");
  const [city, setCity] = useState("Москва");
  const [selectedReqs, setSelectedReqs] = useState<string[]>(["доставка"]);
  const [selectedSources, setSelectedSources] = useState<SourceType[]>(["web", "maps", "b2b"]);
  const [userTouchedSources, setUserTouchedSources] = useState(false);
  const [optionsOpen, setOptionsOpen] = useState(false);

  useEffect(() => {
    if (!draft) return;
    setCategory(draft.category);
    setCity(draft.city || "Москва");
  }, [draft]);

  const sensorConfigured = health?.sensor_configured ?? false;
  const twogisConfigured = health?.twogis_configured ?? false;

  useEffect(() => {
    if (userTouchedSources) return;
    const defaults: SourceType[] = ["web", "maps", "b2b"];
    if (sensorConfigured) defaults.push("sensor");
    if (twogisConfigured) defaults.push("twogis");
    setSelectedSources(defaults);
  }, [sensorConfigured, twogisConfigured, userTouchedSources]);

  const toggleReq = (req: string) => {
    setSelectedReqs((prev) =>
      prev.includes(req) ? prev.filter((r) => r !== req) : [...prev, req],
    );
  };

  const toggleSource = (src: SourceType) => {
    setUserTouchedSources(true);
    setSelectedSources((prev) => {
      if (prev.includes(src)) {
        if (prev.length === 1) return prev;
        return prev.filter((s) => s !== src);
      }
      return [...prev, src];
    });
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const cat = category.trim();
    const ct = city.trim();
    if (!cat || !ct || isSearching) return;
    onSubmitSearch({
      category: cat,
      city: ct,
      requirements: selectedReqs,
      sources: selectedSources,
    });
  };

  const SOURCE_OPTIONS: { key: SourceType; label: string; enabled: boolean }[] = [
    { key: "web", label: "Сайты (Web)", enabled: true },
    { key: "maps", label: "Карты и справочники", enabled: true },
    { key: "b2b", label: "Российские B2B-каталоги", enabled: true },
    { key: "sensor", label: "Telegram · Sensor", enabled: sensorConfigured },
    { key: "twogis", label: "2GIS API", enabled: twogisConfigured },
  ];

  return (
    <section className="surface-card rounded-xl p-4 sm:p-5">
      <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-2.5 md:grid-cols-12">
        <div className="md:col-span-6">
          <label
            htmlFor="search-category"
            className="mb-1 block text-[11px] font-medium text-[var(--text-muted)]"
          >
            Товар или категория
          </label>
          <div className="relative">
            <PackageSearch className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[var(--text-dim)]" />
            <input
              id="search-category"
              type="text"
              required
              minLength={2}
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="Сыр моцарелла для пиццы оптом"
              className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] py-2 pr-3 pl-9 text-sm text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:bg-[var(--card-bg)] focus:outline-none"
            />
          </div>
        </div>

        <div className="md:col-span-3">
          <label
            htmlFor="search-city"
            className="mb-1 block text-[11px] font-medium text-[var(--text-muted)]"
          >
            Город
          </label>
          <CityAutocomplete
            id="search-city"
            required
            minLength={2}
            value={city}
            onChange={setCity}
            placeholder="Екатеринбург"
          />
        </div>

        <div className="flex items-end md:col-span-3">
          <button
            type="submit"
            disabled={isSearching || category.trim().length < 2 || city.trim().length < 2}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[var(--primary)] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[var(--primary-hover)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Search className="h-4 w-4" />
            <span>{isSearching ? "Ищем..." : "Найти"}</span>
          </button>
        </div>
      </form>

      {/* Quiet single-line options summary + collapsible drawer */}
      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--text-muted)]">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span>
            Требования:{" "}
            <strong className="font-medium text-[var(--text)]">
              {selectedReqs.length > 0 ? selectedReqs.join(", ") : "не заданы"}
            </strong>
          </span>
          <span className="text-[var(--text-dim)]">·</span>
          <span>
            Источники:{" "}
            <strong className="mono-nums font-medium text-[var(--text)]">
              {selectedSources.length}
            </strong>
          </span>
        </div>

        <button
          type="button"
          onClick={() => setOptionsOpen((v) => !v)}
          aria-expanded={optionsOpen}
          className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-[var(--text-muted)] transition hover:bg-[var(--veil)] hover:text-[var(--text)]"
        >
          <SlidersHorizontal className="h-3 w-3" />
          <span>Параметры поиска</span>
          <ChevronDown className={`h-3 w-3 transition ${optionsOpen ? "rotate-180" : ""}`} />
        </button>
      </div>

      {optionsOpen ? (
        <div className="mt-2.5 space-y-2.5 border-t border-[var(--card-border)] pt-2.5 text-xs">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[var(--text-dim)]">Требования:</span>
            {QUICK_REQUIREMENTS.map((req) => {
              const active = selectedReqs.includes(req);
              return (
                <button
                  key={req}
                  type="button"
                  aria-pressed={active}
                  onClick={() => toggleReq(req)}
                  className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 font-medium transition focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--primary)] ${
                    active
                      ? "border-[var(--primary)] bg-[var(--primary)] text-white"
                      : "border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text)]"
                  }`}
                >
                  {active ? <Check className="h-3 w-3 shrink-0" /> : null}
                  <span>{req}</span>
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[var(--text-dim)]">Источники:</span>
            {SOURCE_OPTIONS.filter((o) => o.enabled).map((opt) => {
              const active = selectedSources.includes(opt.key);
              return (
                <button
                  key={opt.key}
                  type="button"
                  aria-pressed={active}
                  onClick={() => toggleSource(opt.key)}
                  className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 font-medium transition focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--primary)] ${
                    active
                      ? "border-[var(--primary)] bg-[var(--primary)] text-white"
                      : "border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:text-[var(--text)]"
                  }`}
                >
                  {active ? <Check className="h-3 w-3 shrink-0" /> : null}
                  <span>{opt.label}</span>
                </button>
              );
            })}
          </div>
        </div>
      ) : null}

      {activeSearchId && searches.length > 0 ? (
        <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-[var(--card-border)] pt-2.5">
          <span className="mr-1 text-[11px] font-medium text-[var(--text-dim)]">Запросы:</span>
          {searches.slice(0, 8).map((s) => {
            const isActive = s.id === activeSearchId;
            return (
              <button
                key={s.id}
                type="button"
                onClick={() => {
                  setCategory(s.category);
                  setCity(s.city);
                  onSelectSearch(s.id);
                }}
                className={`inline-flex max-w-full items-center gap-1.5 rounded-md px-2 py-1 text-left text-xs transition ${
                  isActive
                    ? "bg-[var(--primary-soft)] font-semibold text-[var(--c-link)]"
                    : "text-[var(--text-muted)] hover:bg-[var(--veil)] hover:text-[var(--text)]"
                }`}
              >
                <span className="truncate">{s.category}</span>
                <span className="opacity-45">·</span>
                <span className="shrink-0">{s.city}</span>
                {s.suppliers_count > 0 ? (
                  <span className="mono-nums shrink-0 text-[11px] opacity-65">
                    ({s.suppliers_count})
                  </span>
                ) : null}
              </button>
            );
          })}
        </div>
      ) : null}
    </section>
  );
}
