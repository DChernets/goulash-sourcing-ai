import {
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Download,
  RefreshCw,
  Scale,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  createSearch,
  fetchHealth,
  getExportCsvUrl,
  getSearch,
  listSearches,
  patchSupplier,
  refreshSearch,
  refreshSupplier,
  subscribeSearchStream,
} from "./api";
import { ArchitectureModal } from "./components/ArchitectureModal";
import { CompareModal } from "./components/CompareModal";
import { DecisionBanner } from "./components/DecisionBanner";
import { Header } from "./components/Header";
import { RfqModal } from "./components/RfqModal";
import { SearchBar } from "./components/SearchBar";
import { SearchProgress } from "./components/SearchProgress";
import { SupplierCardRow } from "./components/SupplierCardRow";
import { SupplierDrawer } from "./components/SupplierDrawer";
import {
  type BuyerPrefs,
  DEFAULT_BUYER_PREFS,
  type DecisionPriority,
  buildDecisionRecommendation,
  evaluateSupplierWithPriority,
} from "./decision";
import { type AppTheme, applyTheme, getSavedTheme } from "./themes";
import type {
  CompareResponse,
  HealthResponse,
  ProgressEvent,
  SearchDetail,
  SearchSummary,
  SourceType,
  SupplierCard,
  SupplierStatus,
} from "./types";
import { humanizeFetchError } from "./utils";

type FilterKey =
  | "all"
  | "maps"
  | "b2b"
  | "sensor"
  | "egrul"
  | "price"
  | "moq"
  | "docs"
  | "shortlist";
type SortKey = "score" | "age" | "contacts";

export function App() {
  const [theme, setTheme] = useState<AppTheme["key"]>(() => getSavedTheme());
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [searches, setSearches] = useState<SearchSummary[]>([]);
  const [activeSearch, setActiveSearch] = useState<SearchDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const [isSearching, setIsSearching] = useState(false);
  const [streamEvents, setStreamEvents] = useState<ProgressEvent[]>([]);
  const [streamQueryMeta, setStreamQueryMeta] = useState<{ category: string; city: string } | null>(
    null,
  );
  const streamCleanupRef = useRef<(() => void) | null>(null);

  const [priority, setPriority] = useState<DecisionPriority>("balanced");
  const [buyerPrefs, setBuyerPrefs] = useState<BuyerPrefs>(DEFAULT_BUYER_PREFS);
  const [filterKey, setFilterKey] = useState<FilterKey>("all");
  const [sortKey, setSortKey] = useState<SortKey>("score");
  const [showFailedSites, setShowFailedSites] = useState(false);

  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareOpen, setCompareOpen] = useState(false);
  const [drawerSupplierId, setDrawerSupplierId] = useState<string | null>(null);
  const [refreshingSupplierId, setRefreshingSupplierId] = useState<string | null>(null);
  const [rfqSupplier, setRfqSupplier] = useState<SupplierCard | null>(null);
  const [archOpen, setArchOpen] = useState(false);

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  const loadSearchDetail = async (searchId: string) => {
    setLoadingDetail(true);
    setErrorBanner(null);
    try {
      const detail = await getSearch(searchId);
      setActiveSearch(detail);
      setCompareIds([]);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Не удалось загрузить поиск");
    } finally {
      setLoadingDetail(false);
    }
  };

  useEffect(() => {
    void fetchHealth()
      .then(setHealth)
      .catch(() => null);

    void listSearches()
      .then((items) => {
        setSearches(items);
        const firstDone =
          items.find((s) => s.status === "completed" && s.suppliers_count > 0) || items[0];
        if (firstDone) {
          void loadSearchDetail(firstDone.id);
        }
      })
      .catch((err) => {
        setErrorBanner(
          err instanceof Error ? err.message : "Не удалось загрузить историю поисков",
        );
      });

    return () => {
      streamCleanupRef.current?.();
    };
  }, []);

  const attachStream = (searchId: string, category: string, city: string) => {
    streamCleanupRef.current?.();
    setIsSearching(true);
    setStreamEvents([]);
    setStreamQueryMeta({ category, city });
    setErrorBanner(null);

    streamCleanupRef.current = subscribeSearchStream(
      searchId,
      (ev) => setStreamEvents((prev) => [...prev, ev]),
      () => {
        setIsSearching(false);
        void listSearches().then(setSearches);
        void loadSearchDetail(searchId);
      },
      (msg) => {
        setIsSearching(false);
        setErrorBanner(msg);
        void listSearches().then(setSearches);
        void loadSearchDetail(searchId);
      },
    );
  };

  const handleCreateSearch = async (payload: {
    category: string;
    city: string;
    requirements: string[];
    sources: SourceType[];
  }) => {
    try {
      setErrorBanner(null);
      const created = await createSearch(payload);
      setSearches((prev) => [created, ...prev]);
      attachStream(created.id, created.category, created.city);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Ошибка запуска поиска");
    }
  };

  const handleRefreshActiveSearch = async () => {
    if (!activeSearch || isSearching) return;
    try {
      const refreshed = await refreshSearch(activeSearch.id);
      attachStream(refreshed.id, refreshed.category, refreshed.city);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Не удалось обновить поиск");
    }
  };

  const handlePatchSupplier = async (
    supplierId: string,
    payload: { status?: SupplierStatus; notes?: string },
  ) => {
    const updated = await patchSupplier(supplierId, payload);
    setActiveSearch((prev) =>
      prev
        ? {
            ...prev,
            suppliers: prev.suppliers.map((s) => (s.id === supplierId ? updated : s)),
          }
        : prev,
    );
  };

  const handleRefreshSingleSupplier = async (supplierId: string) => {
    setRefreshingSupplierId(supplierId);
    try {
      const updated = await refreshSupplier(supplierId);
      setActiveSearch((prev) =>
        prev
          ? {
              ...prev,
              suppliers: prev.suppliers.map((s) => (s.id === supplierId ? updated : s)),
            }
          : prev,
      );
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Ошибка обновления карточки");
    } finally {
      setRefreshingSupplierId(null);
    }
  };

  const toggleCompare = (id: string) => {
    setCompareIds((prev) => {
      if (prev.includes(id)) return prev.filter((item) => item !== id);
      if (prev.length >= 4) return prev;
      return [...prev, id];
    });
  };

  const okSuppliers = useMemo(
    () => (activeSearch?.suppliers || []).filter((s) => s.fetch_status === "ok"),
    [activeSearch],
  );
  const failedSuppliers = useMemo(
    () => (activeSearch?.suppliers || []).filter((s) => s.fetch_status !== "ok"),
    [activeSearch],
  );

  const evaluatedOk = useMemo(
    () => okSuppliers.map((s) => evaluateSupplierWithPriority(s, priority, buyerPrefs)),
    [okSuppliers, priority, buyerPrefs],
  );

  const recommendation = useMemo(() => buildDecisionRecommendation(evaluatedOk), [evaluatedOk]);

  const visibleEvaluated = useMemo(() => {
    const filtered = evaluatedOk.filter((ev) => {
      const s = ev.supplier;
      if (filterKey === "maps") return s.source_type === "maps" || s.source_type === "twogis";
      if (filterKey === "b2b") return s.source_type === "b2b";
      if (filterKey === "sensor") return s.source_type === "sensor";
      if (filterKey === "egrul") return s.dadata !== null;
      if (filterKey === "price") return Boolean(s.price_info);
      if (filterKey === "moq") return Boolean(s.min_order);
      if (filterKey === "docs") return s.certificates_and_compliance.length > 0;
      if (filterKey === "shortlist") return s.status === "shortlist";
      return true;
    });

    return [...filtered].sort((a, b) => {
      if (sortKey === "age") {
        return (b.supplier.dadata?.age_years ?? -1) - (a.supplier.dadata?.age_years ?? -1);
      }
      if (sortKey === "contacts") {
        const ca =
          a.supplier.phones.length + a.supplier.emails.length + a.supplier.messengers.length;
        const cb =
          b.supplier.phones.length + b.supplier.emails.length + b.supplier.messengers.length;
        return cb - ca || b.score - a.score;
      }
      return b.score - a.score;
    });
  }, [evaluatedOk, filterKey, sortKey]);

  const drawerSupplier = useMemo(
    () => (activeSearch?.suppliers || []).find((s) => s.id === drawerSupplierId) || null,
    [activeSearch, drawerSupplierId],
  );

  const compareSuppliersList = useMemo(
    () => okSuppliers.filter((s) => compareIds.includes(s.id)),
    [okSuppliers, compareIds],
  );

  const filterCounts = useMemo(
    () => ({
      all: okSuppliers.length,
      maps: okSuppliers.filter((s) => s.source_type === "maps" || s.source_type === "twogis").length,
      b2b: okSuppliers.filter((s) => s.source_type === "b2b").length,
      sensor: okSuppliers.filter((s) => s.source_type === "sensor").length,
      egrul: okSuppliers.filter((s) => s.dadata !== null).length,
      price: okSuppliers.filter((s) => Boolean(s.price_info)).length,
      moq: okSuppliers.filter((s) => Boolean(s.min_order)).length,
      docs: okSuppliers.filter((s) => s.certificates_and_compliance.length > 0).length,
      shortlist: okSuppliers.filter((s) => s.status === "shortlist").length,
    }),
    [okSuppliers],
  );

  const leader1Id = recommendation.primary?.item.supplier.id;
  const leader2Id = recommendation.backup?.item.supplier.id;

  const handleCompareTop3 = () => {
    const topIds = [...evaluatedOk]
      .filter((item) => item.supplier.status !== "rejected")
      .sort((a, b) => b.score - a.score)
      .slice(0, 3)
      .map((item) => item.supplier.id);
    if (topIds.length >= 2) {
      setCompareIds(topIds);
      setCompareOpen(true);
    }
  };

  return (
    <div className="min-h-screen bg-[var(--bg)] pb-24 text-[var(--text)]">
      <Header
        health={health}
        theme={theme}
        onChangeTheme={setTheme}
        onOpenArchitecture={() => setArchOpen(true)}
      />

      <main className="mx-auto max-w-7xl space-y-5 px-4 py-5 sm:px-6">
        <SearchBar
          searches={searches}
          activeSearchId={activeSearch?.id ?? null}
          isSearching={isSearching}
          health={health}
          onSubmitSearch={(payload) => void handleCreateSearch(payload)}
          onSelectSearch={(sid) => void loadSearchDetail(sid)}
        />

        {errorBanner ? (
          <div className="flex items-center gap-2 rounded-xl border border-[var(--badge-red-border)] bg-[var(--badge-red-bg)] px-4 py-3 text-xs font-medium text-[var(--c-red)]">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{errorBanner}</span>
          </div>
        ) : null}

        {isSearching && streamQueryMeta ? (
          <SearchProgress
            events={streamEvents}
            category={streamQueryMeta.category}
            city={streamQueryMeta.city}
          />
        ) : null}

        {activeSearch && !isSearching ? (
          <section className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)] px-4 py-3 shadow-[0_2px_12px_var(--shadow)]">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-base font-bold text-[var(--text)]">
                    {activeSearch.category} - {activeSearch.city}
                  </h1>
                  <span className="mono-nums rounded-full border border-[var(--card-border)] bg-[var(--surface)] px-2.5 py-0.5 text-xs font-semibold text-[var(--text)]">
                    Найдено: {okSuppliers.length}
                  </span>
                  {filterCounts.maps > 0 ? (
                    <span className="mono-nums rounded-full border border-[var(--badge-amber-border)] bg-[var(--badge-amber-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--c-amber)]">
                      Карты: {filterCounts.maps}
                    </span>
                  ) : null}
                  {filterCounts.b2b > 0 ? (
                    <span className="mono-nums rounded-full border border-[var(--primary-border)] bg-[var(--primary-soft)] px-2.5 py-0.5 text-xs font-semibold text-[var(--c-link)]">
                      B2B: {filterCounts.b2b}
                    </span>
                  ) : null}
                  {filterCounts.sensor > 0 ? (
                    <span className="mono-nums rounded-full border border-[var(--badge-cyan-border)] bg-[var(--badge-cyan-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--c-cyan)]">
                      Telegram: {filterCounts.sensor}
                    </span>
                  ) : null}
                  <span className="mono-nums rounded-full border border-[var(--badge-green-border)] bg-[var(--badge-green-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--c-green)]">
                    ЕГРЮЛ: {filterCounts.egrul}
                  </span>
                </div>
                {activeSearch.requirements.length > 0 ? (
                  <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                    Требования: {activeSearch.requirements.join(", ")}
                  </p>
                ) : null}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => void handleRefreshActiveSearch()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-semibold text-[var(--text)] hover:bg-[var(--surface-hover)]"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  <span>Обновить выдачу</span>
                </button>
                {okSuppliers.length > 0 ? (
                  <a
                    href={getExportCsvUrl(activeSearch.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-semibold text-[var(--text)] hover:bg-[var(--surface-hover)]"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>Экспорт CSV</span>
                  </a>
                ) : null}
              </div>
            </div>

            {okSuppliers.length > 0 ? (
              <DecisionBanner
                priority={priority}
                prefs={buyerPrefs}
                recommendation={recommendation}
                onChangePriority={setPriority}
                onChangePrefs={setBuyerPrefs}
                onOpenRfq={(sup) => setRfqSupplier(sup)}
                onOpenDetails={(sup) => setDrawerSupplierId(sup.id)}
                onCompareTop3={handleCompareTop3}
              />
            ) : null}

            {okSuppliers.length > 0 ? (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-1.5">
                  {(
                    [
                      ["all", `Все (${filterCounts.all})`],
                      ...(filterCounts.maps > 0
                        ? ([["maps", `Карты (${filterCounts.maps})`]] as [FilterKey, string][])
                        : []),
                      ...(filterCounts.b2b > 0
                        ? ([["b2b", `B2B-площадки (${filterCounts.b2b})`]] as [FilterKey, string][])
                        : []),
                      ...(filterCounts.sensor > 0
                        ? ([["sensor", `Telegram · Sensor (${filterCounts.sensor})`]] as [
                            FilterKey,
                            string,
                          ][])
                        : []),
                      ["egrul", `С ЕГРЮЛ (${filterCounts.egrul})`],
                      ["price", `С ценой (${filterCounts.price})`],
                      ["moq", `С MOQ (${filterCounts.moq})`],
                      ["docs", `С документами (${filterCounts.docs})`],
                      ["shortlist", `В шортлисте (${filterCounts.shortlist})`],
                    ] as [FilterKey, string][]
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setFilterKey(key)}
                      className={`rounded-lg border px-2.5 py-1.5 text-xs font-semibold transition ${
                        filterKey === key
                          ? "border-[var(--primary)] bg-[var(--primary)] text-white"
                          : "border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                <div className="flex items-center gap-2 text-xs">
                  <span className="text-[var(--text-muted)]">Сортировка:</span>
                  <select
                    aria-label="Сортировка поставщиков"
                    value={sortKey}
                    onChange={(e) => setSortKey(e.target.value as SortKey)}
                    className="rounded-lg border border-[var(--card-border)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs font-semibold text-[var(--text)] focus:border-[var(--primary)] focus:outline-none"
                  >
                    <option value="score">По оценке (под выбранный приоритет)</option>
                    <option value="age">По стажу юрлица (ЕГРЮЛ)</option>
                    <option value="contacts">По числу контактов</option>
                  </select>
                </div>
              </div>
            ) : null}

            {loadingDetail ? (
              <div className="rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)] p-8 text-center text-xs text-[var(--text-muted)]">
                Загружаем карточки поставщиков...
              </div>
            ) : visibleEvaluated.length > 0 ? (
              <div className="space-y-3">
                {visibleEvaluated.map((ev) => {
                  const sup = ev.supplier;
                  const rankIndex =
                    sup.id === leader1Id ? 0 : sup.id === leader2Id ? 1 : null;
                  return (
                    <SupplierCardRow
                      key={sup.id}
                      supplier={sup}
                      displayScore={ev.score}
                      displayComponents={ev.components}
                      priority={priority}
                      rankIndex={rankIndex}
                      selectedForCompare={compareIds.includes(sup.id)}
                      compareDisabled={compareIds.length >= 4}
                      onToggleCompare={toggleCompare}
                      onOpenDetails={(card) => setDrawerSupplierId(card.id)}
                      onOpenRfq={(card) => setRfqSupplier(card)}
                      onChangeStatus={(id, st) => void handlePatchSupplier(id, { status: st })}
                    />
                  );
                })}
              </div>
            ) : (
              <div className="rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)] p-8 text-center text-xs text-[var(--text-muted)]">
                По выбранному фильтру поставщиков нет. Сбросьте фильтр или запустите новый поиск.
              </div>
            )}

            {failedSuppliers.length > 0 ? (
              <div className="rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)]">
                <button
                  type="button"
                  onClick={() => setShowFailedSites((v) => !v)}
                  className="flex w-full items-center justify-between px-4 py-3 text-left text-xs font-medium text-[var(--text-muted)] hover:bg-[var(--veil)]"
                >
                  <span>
                    Сайты, которые не удалось прочитать автоматически ({failedSuppliers.length})
                  </span>
                  {showFailedSites ? (
                    <ChevronUp className="h-4 w-4" />
                  ) : (
                    <ChevronDown className="h-4 w-4" />
                  )}
                </button>
                {showFailedSites ? (
                  <div className="divide-y divide-[var(--card-border)] border-t border-[var(--card-border)] px-4 py-2 text-xs">
                    {failedSuppliers.map((f) => (
                      <div key={f.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                        <a
                          href={f.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="font-semibold text-[var(--c-link)] hover:underline"
                        >
                          {f.domain}
                        </a>
                        <span className="text-[var(--text-muted)]">
                          {humanizeFetchError(f.fetch_status, f.product_assortment_summary)}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : null}
              </div>
            ) : null}
          </section>
        ) : null}
      </main>

      {compareIds.length >= 1 ? (
        <div className="fixed inset-x-0 bottom-4 z-40 mx-auto flex max-w-xl items-center justify-between gap-3 rounded-2xl border border-[var(--border-strong)] bg-[var(--header-bg)] px-4 py-3 text-xs text-[var(--text)] shadow-2xl">
          <div>
            Выбрано для сравнения: <span className="mono-nums font-bold">{compareIds.length}</span>{" "}
            (нужно 2-4)
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setCompareIds([])}
              className="rounded-lg px-2.5 py-1.5 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
            >
              Сбросить
            </button>
            <button
              type="button"
              disabled={compareIds.length < 2}
              onClick={() => setCompareOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 py-1.5 font-semibold text-white transition hover:bg-[var(--primary-hover)] disabled:cursor-not-allowed disabled:opacity-45"
            >
              <Scale className="h-3.5 w-3.5" />
              <span>Сравнить выбранных</span>
            </button>
          </div>
        </div>
      ) : null}

      <SupplierDrawer
        supplier={drawerSupplier}
        isRefreshing={refreshingSupplierId !== null && refreshingSupplierId === drawerSupplier?.id}
        onClose={() => setDrawerSupplierId(null)}
        onSaveMeta={handlePatchSupplier}
        onRefreshSupplier={handleRefreshSingleSupplier}
        onOpenRfq={(card) => setRfqSupplier(card)}
      />

      <RfqModal
        supplier={rfqSupplier}
        searchCity={activeSearch?.city || "Москва"}
        defaultRequirements={activeSearch?.requirements || []}
        onClose={() => setRfqSupplier(null)}
        onMarkRfqSent={async (id, status) => {
          await handlePatchSupplier(id, { status });
        }}
      />

      {compareOpen ? (
        <CompareModal
          suppliers={compareSuppliersList}
          existingComparisons={activeSearch?.comparisons || []}
          onClose={() => setCompareOpen(false)}
          onOpenRfq={(card) => setRfqSupplier(card)}
          onComparisonSaved={(cmp: CompareResponse) => {
            setActiveSearch((prev) =>
              prev ? { ...prev, comparisons: [cmp, ...prev.comparisons] } : prev,
            );
          }}
        />
      ) : null}

      <ArchitectureModal open={archOpen} onClose={() => setArchOpen(false)} />
    </div>
  );
}

export default App;
