import {
  AlertCircle,
  ArrowLeft,
  ChevronDown,
  ChevronUp,
  Clock,
  Download,
  Loader2,
  RefreshCw,
  Scale,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  checkSupplierReviews,
  createSearch,
  fetchAuthMe,
  fetchHealth,
  getExportCsvUrl,
  getSearch,
  listSearches,
  logoutUser,
  patchSupplier,
  refreshSearch,
  refreshSupplier,
  subscribeSearchStream,
} from "./api";
import { ArchitectureModal } from "./components/ArchitectureModal";
import { AuthScreen } from "./components/AuthScreen";
import { CompareModal } from "./components/CompareModal";
import { DecisionBanner } from "./components/DecisionBanner";
import { Header } from "./components/Header";
import { RfqModal } from "./components/RfqModal";
import { SearchBar } from "./components/SearchBar";
import { SearchProgress } from "./components/SearchProgress";
import { SupplierCardRow } from "./components/SupplierCardRow";
import { SupplierDrawer } from "./components/SupplierDrawer";
import { UsersAdminModal } from "./components/UsersAdminModal";
import {
  type BuyerPrefs,
  DEFAULT_BUYER_PREFS,
  type DecisionPriority,
  type EvaluatedSupplier,
  PRIORITY_OPTIONS,
  buildDecisionRecommendation,
  evaluateSupplierWithPriority,
} from "./decision";
import { type AppTheme, applyTheme, getSavedTheme } from "./themes";
import type {
  AuthUser,
  CompareResponse,
  HealthResponse,
  ProgressEvent,
  SearchDetail,
  SearchSummary,
  SourceType,
  SupplierCard,
  SupplierStatus,
} from "./types";
import { formatDisplayDomain, formatRuDate, humanizeFetchError } from "./utils";

type TabKey = "all" | "egrul" | "price" | "moq" | "shortlist";
type SourceFilterKey = "all" | "web" | "maps" | "b2b" | "sensor";
type SortKey = "score" | "age" | "contacts";

const STARTER_QUERIES = [
  { category: "сыр моцарелла для пиццы оптом", city: "Екатеринбург" },
  { category: "лосось охлаждённый оптом для ресторанов", city: "Москва" },
  { category: "упаковка для доставки еды и суши оптом", city: "Москва" },
];

export function App() {
  const [theme, setTheme] = useState<AppTheme["key"]>(() => getSavedTheme());
  const [authChecked, setAuthChecked] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [demoEnabled, setDemoEnabled] = useState(true);
  const [minPasswordLen, setMinPasswordLen] = useState(8);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [searches, setSearches] = useState<SearchSummary[]>([]);
  const [activeSearch, setActiveSearch] = useState<SearchDetail | null>(null);
  const [searchDraft, setSearchDraft] = useState<{
    category: string;
    city: string;
    nonce: number;
  } | null>(null);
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
  const [tabKey, setTabKey] = useState<TabKey>("all");
  const [sourceFilter, setSourceFilter] = useState<SourceFilterKey>("all");
  const [sortKey, setSortKey] = useState<SortKey>("score");
  const [filtersOpen, setFiltersOpen] = useState(false);
  const filtersRef = useRef<HTMLDivElement>(null);
  const [showFailedSites, setShowFailedSites] = useState(false);

  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareOpen, setCompareOpen] = useState(false);
  const [drawerSupplierId, setDrawerSupplierId] = useState<string | null>(null);
  const [refreshingSupplierId, setRefreshingSupplierId] = useState<string | null>(null);
  const [checkingReviewsId, setCheckingReviewsId] = useState<string | null>(null);
  const [rfqSupplier, setRfqSupplier] = useState<SupplierCard | null>(null);
  const [archOpen, setArchOpen] = useState(false);
  const [adminOpen, setAdminOpen] = useState(false);

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  useEffect(() => {
    if (!filtersOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (filtersRef.current && !filtersRef.current.contains(e.target as Node)) {
        setFiltersOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setFiltersOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [filtersOpen]);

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

    void fetchAuthMe()
      .then((res) => {
        setDemoEnabled(res.demo_enabled);
        setMinPasswordLen(res.min_password_len);
        setUser(res.authenticated ? res.user : null);
      })
      .catch(() => setUser(null))
      .finally(() => setAuthChecked(true));

    return () => {
      streamCleanupRef.current?.();
    };
  }, []);

  useEffect(() => {
    if (!user) {
      setSearches([]);
      setActiveSearch(null);
      return;
    }
    setActiveSearch(null);
    setErrorBanner(null);
    setSearchDraft({ category: "", city: "Москва", nonce: Date.now() });
    void listSearches()
      .then(setSearches)
      .catch((err) => {
        setErrorBanner(
          err instanceof Error ? err.message : "Не удалось загрузить историю поисков",
        );
      });
  }, [user?.id]);

  const handleNewSearch = () => {
    setActiveSearch(null);
    setCompareIds([]);
    setDrawerSupplierId(null);
    setRfqSupplier(null);
    setErrorBanner(null);
    setSearchDraft({ category: "", city: "Москва", nonce: Date.now() });
  };

  const handleLogout = async () => {
    streamCleanupRef.current?.();
    await logoutUser().catch(() => null);
    setUser(null);
    setSearches([]);
    setActiveSearch(null);
    setIsSearching(false);
    setCompareIds([]);
    setDrawerSupplierId(null);
    setRfqSupplier(null);
    setAdminOpen(false);
    setErrorBanner(null);
  };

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

  const handleCheckSupplierReviews = async (supplierId: string) => {
    setCheckingReviewsId(supplierId);
    try {
      const updated = await checkSupplierReviews(supplierId);
      setActiveSearch((prev) =>
        prev
          ? {
              ...prev,
              suppliers: prev.suppliers.map((s) => (s.id === supplierId ? updated : s)),
            }
          : prev,
      );
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Не удалось проверить отзывы в сети");
    } finally {
      setCheckingReviewsId(null);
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
      if (sourceFilter === "web" && s.source_type !== "web") return false;
      if (sourceFilter === "maps" && s.source_type !== "maps" && s.source_type !== "twogis") {
        return false;
      }
      if (sourceFilter === "b2b" && s.source_type !== "b2b") return false;
      if (sourceFilter === "sensor" && s.source_type !== "sensor") return false;

      if (tabKey === "egrul") return s.dadata !== null;
      if (tabKey === "price") return Boolean(s.price_info);
      if (tabKey === "moq") return Boolean(s.min_order);
      if (tabKey === "shortlist") return s.status === "shortlist";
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
  }, [evaluatedOk, tabKey, sourceFilter, sortKey]);

  const drawerSupplier = useMemo(
    () => (activeSearch?.suppliers || []).find((s) => s.id === drawerSupplierId) || null,
    [activeSearch, drawerSupplierId],
  );

  const regionGroups = useMemo(() => {
    const city = activeSearch?.city || "";
    const byMatch = (match: "local" | "federal" | "unknown") =>
      visibleEvaluated.filter((ev) => (ev.supplier.score_breakdown.region_match ?? "unknown") === match);
    const groups = [
      { key: "local" as const, title: `Доставка в ${city}: подтверждена`, items: byMatch("local") },
      { key: "federal" as const, title: `Другие регионы — доставку в ${city} уточнить`, items: byMatch("federal") },
      { key: "unknown" as const, title: "Регион работы не определён", items: byMatch("unknown") },
    ];
    return groups.filter((g) => g.items.length > 0);
  }, [visibleEvaluated, activeSearch]);

  const compareSuppliersList = useMemo(
    () => okSuppliers.filter((s) => compareIds.includes(s.id)),
    [okSuppliers, compareIds],
  );

  const counts = useMemo(
    () => ({
      all: okSuppliers.length,
      web: okSuppliers.filter((s) => s.source_type === "web").length,
      maps: okSuppliers.filter((s) => s.source_type === "maps" || s.source_type === "twogis").length,
      b2b: okSuppliers.filter((s) => s.source_type === "b2b").length,
      sensor: okSuppliers.filter((s) => s.source_type === "sensor").length,
      egrul: okSuppliers.filter((s) => s.dadata !== null).length,
      price: okSuppliers.filter((s) => Boolean(s.price_info)).length,
      moq: okSuppliers.filter((s) => Boolean(s.min_order)).length,
      shortlist: okSuppliers.filter((s) => s.status === "shortlist").length,
    }),
    [okSuppliers],
  );

  const leader1Id = recommendation.primary?.item.supplier.id;
  const leader2Id = recommendation.backup?.item.supplier.id;
  const activePrefsCount = Object.values(buyerPrefs).filter(Boolean).length;
  const totalFilterBadge = activePrefsCount + (sourceFilter !== "all" ? 1 : 0);

  const renderSupplierRow = (ev: EvaluatedSupplier) => {
    const sup = ev.supplier;
    const rankIndex = sup.id === leader1Id ? 0 : sup.id === leader2Id ? 1 : null;
    return (
      <SupplierCardRow
        key={sup.id}
        supplier={sup}
        displayScore={ev.score}
        displayComponents={ev.components}
        priority={priority}
        rankIndex={rankIndex}
        targetCity={activeSearch?.city || ""}
        selectedForCompare={compareIds.includes(sup.id)}
        compareDisabled={compareIds.length >= 4}
        checkingReviews={checkingReviewsId !== null && checkingReviewsId === sup.id}
        onToggleCompare={toggleCompare}
        onOpenDetails={(card) => setDrawerSupplierId(card.id)}
        onOpenRfq={(card) => setRfqSupplier(card)}
        onChangeStatus={(id, st) => void handlePatchSupplier(id, { status: st })}
        onCheckReviews={(id) => void handleCheckSupplierReviews(id)}
      />
    );
  };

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

  const summaryBits: string[] = [`${counts.all} поставщиков`];
  if (counts.egrul > 0) summaryBits.push(`${counts.egrul} в ЕГРЮЛ`);
  if (counts.maps > 0) summaryBits.push(`${counts.maps} на картах`);
  if (counts.b2b > 0) summaryBits.push(`${counts.b2b} в B2B`);
  if (counts.sensor > 0) summaryBits.push(`${counts.sensor} в Telegram`);

  if (!authChecked) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[var(--bg)] text-xs text-[var(--text-muted)]">
        <Loader2 className="mr-2 h-4 w-4 animate-spin text-[var(--primary)]" />
        <span>Проверяем сессию...</span>
      </div>
    );
  }

  if (!user) {
    return (
      <AuthScreen
        minPasswordLen={minPasswordLen}
        demoEnabled={demoEnabled}
        theme={theme}
        onChangeTheme={setTheme}
        onAuthenticated={(authedUser) => setUser(authedUser)}
      />
    );
  }

  return (
    <div className="min-h-screen bg-[var(--bg)] pb-24 text-[var(--text)]">
      <Header
        health={health}
        user={user}
        theme={theme}
        onChangeTheme={setTheme}
        onNewSearch={handleNewSearch}
        onOpenArchitecture={() => setArchOpen(true)}
        onOpenUsersAdmin={() => setAdminOpen(true)}
        onLogout={() => void handleLogout()}
      />

      <main className="mx-auto max-w-6xl space-y-5 px-4 py-5 sm:px-6">
        <SearchBar
          searches={searches}
          activeSearchId={activeSearch?.id ?? null}
          isSearching={isSearching}
          health={health}
          draft={searchDraft}
          onSubmitSearch={(payload) => void handleCreateSearch(payload)}
          onSelectSearch={(sid) => void loadSearchDetail(sid)}
        />

        {!activeSearch && !isSearching && !loadingDetail ? (
          searches.length > 0 ? (
            <section className="space-y-3 pt-1">
              <div className="flex items-center justify-between gap-2">
                <h2 className="flex items-center gap-1.5 text-sm font-semibold text-[var(--text)]">
                  <Clock className="h-4 w-4 text-[var(--text-dim)]" />
                  <span>История ваших поисков ({searches.length})</span>
                </h2>
                <span className="text-xs text-[var(--text-dim)]">
                  Или введите новый запрос выше
                </span>
              </div>

              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                {searches.slice(0, 12).map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => {
                      setSearchDraft({
                        category: s.category,
                        city: s.city,
                        nonce: Date.now(),
                      });
                      void loadSearchDetail(s.id);
                    }}
                    className="surface-card flex items-start justify-between gap-3 rounded-xl px-4 py-3 text-left transition hover:border-[var(--border-strong)]"
                  >
                    <div className="min-w-0">
                      <div className="truncate text-sm font-semibold text-[var(--text)]">
                        {s.category}
                      </div>
                      <div className="mt-0.5 text-xs text-[var(--text-muted)]">
                        {s.city} · {formatRuDate(s.created_at)}
                      </div>
                    </div>
                    <div className="shrink-0 text-right">
                      <div className="mono-nums text-xs font-semibold text-[var(--c-link)]">
                        {s.suppliers_count} пост.
                      </div>
                      {s.top_score !== null ? (
                        <div className="mono-nums text-[11px] text-[var(--text-dim)]">
                          топ {s.top_score}/100
                        </div>
                      ) : null}
                    </div>
                  </button>
                ))}
              </div>
            </section>
          ) : (
            <section className="space-y-3 pt-1">
              <div className="flex items-center gap-1.5 text-sm font-semibold text-[var(--text)]">
                <Sparkles className="h-4 w-4 text-[var(--primary)]" />
                <span>Начните первый поиск поставщиков</span>
              </div>
              <p className="text-xs text-[var(--text-muted)]">
                Ваш аккаунт чистый — история поисков и контакты изолированы от других пользователей.
                Введите категорию и город выше или выберите шаблон:
              </p>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                {STARTER_QUERIES.map((tpl) => (
                  <button
                    key={`${tpl.category}-${tpl.city}`}
                    type="button"
                    onClick={() =>
                      setSearchDraft({
                        category: tpl.category,
                        city: tpl.city,
                        nonce: Date.now(),
                      })
                    }
                    className="surface-card rounded-xl px-4 py-3 text-left transition hover:border-[var(--primary-border)]"
                  >
                    <div className="text-xs font-semibold text-[var(--text)]">{tpl.category}</div>
                    <div className="mt-1 text-[11px] text-[var(--text-muted)]">{tpl.city}</div>
                  </button>
                ))}
              </div>
            </section>
          )
        ) : null}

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
            {/* Calm typographic results header directly on canvas (no extra boxed chrome) */}
            <div className="flex flex-wrap items-end justify-between gap-3 pt-1">
              <div>
                <h1 className="text-lg font-bold tracking-tight text-[var(--text)]">
                  {activeSearch.category} - {activeSearch.city}
                </h1>
                <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                  {summaryBits.join(" · ")}
                  {activeSearch.requirements.length > 0
                    ? ` · требования: ${activeSearch.requirements.join(", ")}`
                    : ""}
                </p>
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={handleNewSearch}
                  className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-[var(--text-muted)] transition hover:bg-[var(--veil)] hover:text-[var(--text)]"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  <span>Новый поиск</span>
                </button>
                <button
                  type="button"
                  onClick={() => void handleRefreshActiveSearch()}
                  className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-[var(--text-muted)] transition hover:bg-[var(--veil)] hover:text-[var(--text)]"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  <span>Обновить</span>
                </button>
                {okSuppliers.length > 0 ? (
                  <a
                    href={getExportCsvUrl(activeSearch.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-[var(--text-muted)] transition hover:bg-[var(--veil)] hover:text-[var(--text)]"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>CSV</span>
                  </a>
                ) : null}
              </div>
            </div>

            {okSuppliers.length > 0 ? (
              <DecisionBanner
                recommendation={recommendation}
                hasActivePrefs={activePrefsCount > 0}
                onOpenRfq={(sup) => setRfqSupplier(sup)}
                onOpenDetails={(sup) => setDrawerSupplierId(sup.id)}
                onCompareTop3={handleCompareTop3}
              />
            ) : null}

            {/* Unified list controls right above the supplier list */}
            {okSuppliers.length > 0 ? (
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--card-border)] pb-2">
                <nav className="flex flex-wrap items-center gap-1" aria-label="Фильтр списка">
                  {(
                    [
                      ["all", `Все`, counts.all],
                      ["egrul", `ЕГРЮЛ`, counts.egrul],
                      ["price", `С ценой`, counts.price],
                      ["moq", `С MOQ`, counts.moq],
                      ["shortlist", `Шортлист`, counts.shortlist],
                    ] as [TabKey, string, number][]
                  ).map(([key, label, cnt]) => {
                    const active = tabKey === key;
                    return (
                      <button
                        key={key}
                        type="button"
                        onClick={() => setTabKey(key)}
                        className={`relative rounded-md px-2.5 py-1.5 text-xs transition ${
                          active
                            ? "font-semibold text-[var(--c-link)]"
                            : "font-medium text-[var(--text-muted)] hover:bg-[var(--veil)] hover:text-[var(--text)]"
                        }`}
                      >
                        <span>
                          {label}{" "}
                          <span className="mono-nums opacity-70">{cnt}</span>
                        </span>
                        {active ? (
                          <span className="absolute right-2 -bottom-2 left-2 h-0.5 rounded-full bg-[var(--primary)]" />
                        ) : null}
                      </button>
                    );
                  })}
                </nav>

                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <label className="inline-flex items-center gap-1.5 text-[var(--text-muted)]">
                    <span className="hidden sm:inline">Приоритет:</span>
                    <select
                      aria-label="Приоритет выбора поставщика"
                      value={priority}
                      onChange={(e) => setPriority(e.target.value as DecisionPriority)}
                      className="rounded-lg border border-[var(--card-border)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs font-medium text-[var(--text)] focus:border-[var(--primary)] focus:outline-none"
                    >
                      {PRIORITY_OPTIONS.map((opt) => (
                        <option key={opt.key} value={opt.key}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <div className="relative" ref={filtersRef}>
                    <button
                      type="button"
                      onClick={() => setFiltersOpen((v) => !v)}
                      aria-expanded={filtersOpen}
                      className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                        totalFilterBadge > 0
                          ? "border-[var(--primary-border)] bg-[var(--primary-soft)] text-[var(--c-link)]"
                          : "border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text-muted)] hover:text-[var(--text)]"
                      }`}
                    >
                      <SlidersHorizontal className="h-3.5 w-3.5" />
                      <span>
                        Фильтры{totalFilterBadge > 0 ? ` (${totalFilterBadge})` : ""}
                      </span>
                    </button>

                    {filtersOpen ? (
                      <div className="absolute right-0 top-full z-30 mt-2 w-72 rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)] p-3.5 text-xs shadow-[0_12px_30px_var(--shadow)]">
                        <div className="mb-2 flex items-center justify-between">
                          <span className="font-bold text-[var(--text)]">
                            Источник и условия
                          </span>
                          {totalFilterBadge > 0 ? (
                            <button
                              type="button"
                              onClick={() => {
                                setSourceFilter("all");
                                setBuyerPrefs(DEFAULT_BUYER_PREFS);
                              }}
                              className="text-[11px] font-semibold text-[var(--c-link)] hover:underline"
                            >
                              Сбросить
                            </button>
                          ) : null}
                        </div>

                        <div className="mb-3 space-y-1 border-b border-[var(--card-border)] pb-3">
                          <div className="mb-1.5 text-[11px] font-medium text-[var(--text-dim)]">
                            По источнику
                          </div>
                          <div className="flex flex-wrap gap-1.5">
                            {(
                              [
                                ["all", `Все (${counts.all})`],
                                ...(counts.web > 0 ? [["web", `Сайты (${counts.web})`]] : []),
                                ...(counts.maps > 0 ? [["maps", `Карты (${counts.maps})`]] : []),
                                ...(counts.b2b > 0 ? [["b2b", `B2B (${counts.b2b})`]] : []),
                                ...(counts.sensor > 0
                                  ? [["sensor", `Telegram (${counts.sensor})`]]
                                  : []),
                              ] as [SourceFilterKey, string][]
                            ).map(([k, lbl]) => (
                              <button
                                key={k}
                                type="button"
                                onClick={() => setSourceFilter(k)}
                                className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
                                  sourceFilter === k
                                    ? "bg-[var(--primary)] text-white"
                                    : "bg-[var(--surface)] text-[var(--text-muted)] hover:text-[var(--text)]"
                                }`}
                              >
                                {lbl}
                              </button>
                            ))}
                          </div>
                        </div>

                        <div className="space-y-1.5">
                          <div className="text-[11px] font-medium text-[var(--text-dim)]">
                            Приоритет в рекомендации #1
                          </div>
                          {(
                            [
                              ["onlyEgrul", "Только с действующим ЕГРЮЛ"],
                              ["onlyDirectMessenger", "Только с личным Telegram / WA"],
                              ["needDocs", "Нужны документы (Меркурий / ЭДО)"],
                              ["needSmallMoq", "Нужен понятный MOQ"],
                            ] as [keyof BuyerPrefs, string][]
                          ).map(([key, label]) => (
                            <label
                              key={key}
                              className="flex cursor-pointer items-center gap-2 rounded-md p-1 hover:bg-[var(--veil)]"
                            >
                              <input
                                type="checkbox"
                                checked={buyerPrefs[key]}
                                onChange={(e) =>
                                  setBuyerPrefs({ ...buyerPrefs, [key]: e.target.checked })
                                }
                                className="h-3.5 w-3.5 rounded accent-[var(--primary)]"
                              />
                              <span className="text-[var(--text)]">{label}</span>
                            </label>
                          ))}
                        </div>
                      </div>
                    ) : null}
                  </div>

                  <select
                    aria-label="Сортировка поставщиков"
                    value={sortKey}
                    onChange={(e) => setSortKey(e.target.value as SortKey)}
                    className="rounded-lg border border-[var(--card-border)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs font-medium text-[var(--text)] focus:border-[var(--primary)] focus:outline-none"
                  >
                    <option value="score">По оценке</option>
                    <option value="age">По стажу ЕГРЮЛ</option>
                    <option value="contacts">По контактам</option>
                  </select>
                </div>
              </div>
            ) : null}

            {loadingDetail ? (
              <div className="surface-card rounded-xl p-8 text-center text-xs text-[var(--text-muted)]">
                Загружаем карточки поставщиков...
              </div>
            ) : visibleEvaluated.length > 0 ? (
              regionGroups.length > 1 ? (
                <div className="space-y-5">
                  {regionGroups.map((group) => (
                    <div key={group.key} className="space-y-3">
                      <div className="flex items-center justify-between px-1">
                        <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
                          {group.title}
                        </h3>
                        <span className="text-xs text-[var(--text-muted)]">{group.items.length}</span>
                      </div>
                      {group.items.map(renderSupplierRow)}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="space-y-3">{visibleEvaluated.map(renderSupplierRow)}</div>
              )
            ) : (
              <div className="surface-card rounded-xl p-8 text-center text-xs text-[var(--text-muted)]">
                По выбранным фильтрам поставщиков нет. Сбросьте фильтры или выберите вкладку "Все".
              </div>
            )}

            {failedSuppliers.length > 0 ? (
              <div className="surface-card rounded-xl">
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
                          className="font-medium text-[var(--c-link)] hover:underline"
                        >
                          {formatDisplayDomain(f.domain)}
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
        <div className="fixed inset-x-0 bottom-4 z-40 mx-auto flex max-w-xl items-center justify-between gap-3 rounded-2xl border border-[var(--border-strong)] bg-[var(--header-bg)] px-4 py-2.5 text-xs text-[var(--text)] shadow-2xl">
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
              <span>Сравнить</span>
            </button>
          </div>
        </div>
      ) : null}

      <SupplierDrawer
        supplier={drawerSupplier}
        isRefreshing={refreshingSupplierId !== null && refreshingSupplierId === drawerSupplier?.id}
        isCheckingReviews={checkingReviewsId !== null && checkingReviewsId === drawerSupplier?.id}
        onClose={() => setDrawerSupplierId(null)}
        onSaveMeta={handlePatchSupplier}
        onRefreshSupplier={handleRefreshSingleSupplier}
        onCheckReviews={handleCheckSupplierReviews}
        onOpenRfq={(card) => setRfqSupplier(card)}
      />

      <RfqModal
        supplier={rfqSupplier}
        userId={user.id}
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

      {user.is_admin ? (
        <UsersAdminModal
          open={adminOpen}
          currentUserId={user.id}
          onClose={() => setAdminOpen(false)}
        />
      ) : null}
    </div>
  );
}

export default App;
