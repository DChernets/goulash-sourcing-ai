import { Clock, Globe, MapPin, PackageSearch, Search, Send, Sparkles } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import type { SearchSummary, SourceType } from "../types";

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
  sensorConfigured: boolean;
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
  sensorConfigured,
  onSubmitSearch,
  onSelectSearch,
}: SearchBarProps) {
  const [category, setCategory] = useState("");
  const [city, setCity] = useState("Москва");
  const [selectedReqs, setSelectedReqs] = useState<string[]>(["доставка"]);
  const [selectedSources, setSelectedSources] = useState<SourceType[]>(["web"]);
  const [userTouchedSources, setUserTouchedSources] = useState(false);

  useEffect(() => {
    if (sensorConfigured && !userTouchedSources) {
      setSelectedSources(["web", "sensor"]);
    }
  }, [sensorConfigured, userTouchedSources]);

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

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs sm:p-5">
      <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-3 md:grid-cols-12">
        <div className="md:col-span-6">
          <label
            htmlFor="search-category"
            className="mb-1 block text-xs font-medium text-slate-600"
          >
            Категория или товар
          </label>
          <div className="relative">
            <PackageSearch className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              id="search-category"
              type="text"
              required
              minLength={2}
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="Например: сыр моцарелла для пиццы оптом"
              className="w-full rounded-lg border border-slate-300 bg-white py-2.5 pr-3 pl-9 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:ring-2 focus:ring-teal-600/15 focus:outline-none"
            />
          </div>
        </div>

        <div className="md:col-span-3">
          <label htmlFor="search-city" className="mb-1 block text-xs font-medium text-slate-600">
            Город или регион
          </label>
          <div className="relative">
            <MapPin className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              id="search-city"
              type="text"
              required
              minLength={2}
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="Екатеринбург"
              className="w-full rounded-lg border border-slate-300 bg-white py-2.5 pr-3 pl-9 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:ring-2 focus:ring-teal-600/15 focus:outline-none"
            />
          </div>
        </div>

        <div className="flex items-end md:col-span-3">
          <button
            type="submit"
            disabled={isSearching || category.trim().length < 2 || city.trim().length < 2}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-teal-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            <Search className="h-4 w-4" />
            <span>{isSearching ? "Ищем..." : "Найти поставщиков"}</span>
          </button>
        </div>
      </form>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs text-slate-500">Требования:</span>
          {QUICK_REQUIREMENTS.map((req) => {
            const active = selectedReqs.includes(req);
            return (
              <button
                key={req}
                type="button"
                onClick={() => toggleReq(req)}
                className={`rounded-full border px-2.5 py-1 text-xs font-medium transition ${
                  active
                    ? "border-teal-600 bg-teal-50 text-teal-800"
                    : "border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100"
                }`}
              >
                {req}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs text-slate-500">Источники:</span>
          <button
            type="button"
            onClick={() => toggleSource("web")}
            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium transition ${
              selectedSources.includes("web")
                ? "border-sky-600 bg-sky-50 text-sky-800"
                : "border-slate-200 bg-white text-slate-500 hover:bg-slate-50"
            }`}
          >
            <Globe className="h-3 w-3" />
            <span>Web и сайты</span>
          </button>

          {sensorConfigured ? (
            <button
              type="button"
              onClick={() => toggleSource("sensor")}
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium transition ${
                selectedSources.includes("sensor")
                  ? "border-cyan-600 bg-cyan-50 text-cyan-800"
                  : "border-slate-200 bg-white text-slate-500 hover:bg-slate-50"
              }`}
            >
              <Send className="h-3 w-3" />
              <span>Telegram (Sensor)</span>
            </button>
          ) : null}
        </div>
      </div>

      {searches.length > 0 ? (
        <div className="mt-4 border-t border-slate-100 pt-3">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-medium text-slate-500">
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
                      ? "border-teal-600 bg-teal-50/70 font-medium text-teal-900"
                      : "border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50"
                  }`}
                >
                  {s.is_preset ? (
                    <Sparkles className="h-3 w-3 shrink-0 text-teal-600" />
                  ) : null}
                  <span className="truncate">{s.category}</span>
                  <span className="shrink-0 text-slate-400">·</span>
                  <span className="shrink-0 text-slate-600">{s.city}</span>
                  {s.suppliers_count > 0 ? (
                    <span className="ml-0.5 shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600 tabular-nums">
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
