import {
  Building2,
  Clock,
  Globe,
  MapPin,
  MapPinned,
  PackageSearch,
  Search,
  Send,
  Sparkles,
  Store,
} from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import type { HealthResponse, SearchSummary, SourceType } from "../types";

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
  onSubmitSearch,
  onSelectSearch,
}: SearchBarProps) {
  const [category, setCategory] = useState("");
  const [city, setCity] = useState("Москва");
  const [selectedReqs, setSelectedReqs] = useState<string[]>(["доставка"]);
  const [selectedSources, setSelectedSources] = useState<SourceType[]>(["web", "maps", "b2b"]);
  const [userTouchedSources, setUserTouchedSources] = useState(false);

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

  const sourceChipClass = (active: boolean) =>
    `inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium transition ${
      active
        ? "border-[var(--primary-border)] bg-[var(--primary-soft)] text-[var(--c-link)]"
        : "border-[var(--card-border)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
    }`;

  return (
    <section className="rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)] p-4 shadow-[0_4px_18px_var(--shadow)] sm:p-5">
      <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-3 md:grid-cols-12">
        <div className="md:col-span-6">
          <label
            htmlFor="search-category"
            className="mb-1 block text-xs font-semibold text-[var(--text-muted)]"
          >
            Категория или товар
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
              placeholder="Например: сыр моцарелла для пиццы оптом"
              className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] py-2.5 pr-3 pl-9 text-sm text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:outline-none"
            />
          </div>
        </div>

        <div className="md:col-span-3">
          <label
            htmlFor="search-city"
            className="mb-1 block text-xs font-semibold text-[var(--text-muted)]"
          >
            Город или регион
          </label>
          <div className="relative">
            <MapPin className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[var(--text-dim)]" />
            <input
              id="search-city"
              type="text"
              required
              minLength={2}
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="Екатеринбург"
              className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] py-2.5 pr-3 pl-9 text-sm text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:outline-none"
            />
          </div>
        </div>

        <div className="flex items-end md:col-span-3">
          <button
            type="submit"
            disabled={isSearching || category.trim().length < 2 || city.trim().length < 2}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[var(--primary)] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[var(--primary-hover)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Search className="h-4 w-4" />
            <span>{isSearching ? "Ищем..." : "Найти поставщиков"}</span>
          </button>
        </div>
      </form>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs font-medium text-[var(--text-muted)]">Требования:</span>
          {QUICK_REQUIREMENTS.map((req) => {
            const active = selectedReqs.includes(req);
            return (
              <button
                key={req}
                type="button"
                onClick={() => toggleReq(req)}
                className={`rounded-full border px-2.5 py-1 text-xs font-medium transition ${
                  active
                    ? "border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--c-link)]"
                    : "border-[var(--card-border)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
                }`}
              >
                {req}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs font-medium text-[var(--text-muted)]">Источники:</span>
          <button
            type="button"
            onClick={() => toggleSource("web")}
            className={sourceChipClass(selectedSources.includes("web"))}
          >
            <Globe className="h-3 w-3" />
            <span>Web</span>
          </button>

          <button
            type="button"
            onClick={() => toggleSource("maps")}
            className={sourceChipClass(selectedSources.includes("maps"))}
            title="Оптовые склады и базы в городе через Google Maps"
          >
            <MapPinned className="h-3 w-3" />
            <span>Карты</span>
          </button>

          <button
            type="button"
            onClick={() => toggleSource("b2b")}
            className={sourceChipClass(selectedSources.includes("b2b"))}
            title="Российские B2B-площадки и сайты заводов"
          >
            <Store className="h-3 w-3" />
            <span>B2B-каталоги</span>
          </button>

          {sensorConfigured ? (
            <button
              type="button"
              onClick={() => toggleSource("sensor")}
              className={sourceChipClass(selectedSources.includes("sensor"))}
              title="Оптовые Telegram-чаты (Sensor)"
            >
              <Send className="h-3 w-3" />
              <span>Telegram (Sensor)</span>
            </button>
          ) : null}

          {twogisConfigured ? (
            <button
              type="button"
              onClick={() => toggleSource("twogis")}
              className={sourceChipClass(selectedSources.includes("twogis"))}
              title="Справочник организаций 2GIS API"
            >
              <Building2 className="h-3 w-3" />
              <span>2GIS API</span>
            </button>
          ) : null}
        </div>
      </div>

      {searches.length > 0 ? (
        <div className="mt-4 border-t border-[var(--card-border)] pt-3">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[var(--text-muted)]">
            <Clock className="h-3.5 w-3.5" />
            <span>Готовые пресеты и история поисков:</span>
          </div>
          <div className="flex flex-wrap gap-2">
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
                  className={`inline-flex max-w-full items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-left text-xs transition ${
                    isActive
                      ? "border-[var(--primary)] bg-[var(--primary-soft)] font-semibold text-[var(--text)]"
                      : "border-[var(--card-border)] bg-[var(--surface)] text-[var(--text-muted)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
                  }`}
                >
                  {s.is_preset ? (
                    <Sparkles className="h-3 w-3 shrink-0 text-[var(--c-link)]" />
                  ) : null}
                  <span className="truncate text-[var(--text)]">{s.category}</span>
                  <span className="shrink-0 opacity-50">·</span>
                  <span className="shrink-0">{s.city}</span>
                  {s.suppliers_count > 0 ? (
                    <span className="mono-nums ml-0.5 shrink-0 rounded bg-[var(--card-bg)] px-1.5 py-0.5 text-[11px] font-semibold text-[var(--text)]">
                      {s.suppliers_count}
                    </span>
                  ) : null}
                </button>
              );
            })}
          </div>
        </div>
      ) : null}
    </section>
  );
}
