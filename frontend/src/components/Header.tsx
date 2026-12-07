import { BookOpen, Check, CheckCircle2, ChevronDown, Code2, Palette } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { APP_THEMES, type AppTheme } from "../themes";
import type { HealthResponse } from "../types";

interface HeaderProps {
  health: HealthResponse | null;
  theme: AppTheme["key"];
  onChangeTheme: (theme: AppTheme["key"]) => void;
  onOpenArchitecture: () => void;
}

export function Header({ health, theme, onChangeTheme, onOpenArchitecture }: HeaderProps) {
  const [themeMenuOpen, setThemeMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  const currentTheme = APP_THEMES.find((t) => t.key === theme) || APP_THEMES[0];

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setThemeMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setThemeMenuOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  return (
    <header className="sticky top-0 z-40 border-b border-[var(--card-border)] bg-[var(--header-bg)] shadow-[0_4px_20px_var(--shadow)]">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-sm font-extrabold text-white shadow-sm"
            style={{ background: "linear-gradient(135deg, var(--primary), #ec4899)" }}
          >
            G
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-base font-bold tracking-tight text-[var(--text)]">
                Goulash Sourcing AI
              </span>
              <span className="hidden rounded-full border border-[var(--primary-border)] bg-[var(--primary-soft)] px-2 py-0.5 text-[11px] font-semibold text-[var(--c-link)] sm:inline-flex">
                HoReCa Procurement
              </span>
            </div>
            <p className="text-xs text-[var(--text-muted)]">
              Поиск, проверка ЕГРЮЛ и выбор поставщиков для ресторанов доставки
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {health ? (
            <div className="hidden items-center gap-1.5 lg:flex">
              {health.dadata_configured ? (
                <span
                  className="inline-flex items-center gap-1 rounded-full border border-[var(--badge-green-border)] bg-[var(--badge-green-bg)] px-2.5 py-1 text-[11px] font-semibold text-[var(--c-green)]"
                  title="Проверка юрлиц по ИНН и названию через DaData ЕГРЮЛ"
                >
                  <CheckCircle2 className="h-3 w-3" />
                  <span>ЕГРЮЛ</span>
                </span>
              ) : null}
              {health.maps_configured !== false ? (
                <span
                  className="inline-flex items-center gap-1 rounded-full border border-[var(--badge-sky-border)] bg-[var(--badge-sky-bg)] px-2.5 py-1 text-[11px] font-semibold text-[var(--c-sky)]"
                  title="Поиск складов и дистрибьюторов на Google Maps"
                >
                  <CheckCircle2 className="h-3 w-3" />
                  <span>Карты</span>
                </span>
              ) : null}
              {health.sensor_configured ? (
                <span
                  className="inline-flex items-center gap-1 rounded-full border border-[var(--badge-cyan-border)] bg-[var(--badge-cyan-bg)] px-2.5 py-1 text-[11px] font-semibold text-[var(--c-cyan)]"
                  title="Мониторинг 16 оптовых Telegram-чатов (Sensor)"
                >
                  <CheckCircle2 className="h-3 w-3" />
                  <span>Telegram · Sensor</span>
                </span>
              ) : null}
              {health.twogis_configured ? (
                <span
                  className="inline-flex items-center gap-1 rounded-full border border-[var(--badge-amber-border)] bg-[var(--badge-amber-bg)] px-2.5 py-1 text-[11px] font-semibold text-[var(--c-amber)]"
                  title="Подключён справочник 2GIS Places API"
                >
                  <CheckCircle2 className="h-3 w-3" />
                  <span>2GIS</span>
                </span>
              ) : null}
            </div>
          ) : null}

          <div className="relative" ref={menuRef}>
            <button
              type="button"
              onClick={() => setThemeMenuOpen((v) => !v)}
              aria-haspopup="listbox"
              aria-expanded={themeMenuOpen}
              title={`Тема оформления: ${currentTheme.label}`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs font-semibold text-[var(--text)] transition hover:bg-[var(--surface-hover)]"
            >
              <span
                className="inline-block h-3.5 w-3.5 shrink-0 rounded-full border border-[var(--border-strong)]"
                style={{ backgroundColor: currentTheme.color }}
              />
              <Palette className="h-3.5 w-3.5 text-[var(--text-muted)] sm:hidden" />
              <span className="hidden sm:inline">{currentTheme.label}</span>
              <ChevronDown className="h-3 w-3 text-[var(--text-muted)]" />
            </button>

            {themeMenuOpen ? (
              <div
                role="listbox"
                aria-label="Выбор цветовой темы"
                className="absolute right-0 top-full z-50 mt-2 w-60 rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)] p-1.5 shadow-[0_12px_30px_var(--shadow)]"
              >
                <div className="px-2 py-1 text-[10px] font-semibold tracking-wider text-[var(--text-dim)] uppercase">
                  Цветовая тема
                </div>
                {APP_THEMES.map((t) => {
                  const active = t.key === theme;
                  return (
                    <button
                      key={t.key}
                      type="button"
                      role="option"
                      aria-selected={active}
                      title={t.desc}
                      onClick={() => {
                        onChangeTheme(t.key);
                        setThemeMenuOpen(false);
                      }}
                      className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-xs transition hover:bg-[var(--veil)] ${
                        active ? "bg-[var(--veil)] font-bold text-[var(--text)]" : "text-[var(--text)]"
                      }`}
                    >
                      <span
                        className="inline-block h-3.5 w-3.5 shrink-0 rounded-full border border-[var(--border-strong)]"
                        style={{ backgroundColor: t.color }}
                      />
                      <div className="min-w-0 flex-1">
                        <div className="truncate">{t.label}</div>
                        <div className="truncate text-[10px] font-normal text-[var(--text-muted)]">
                          {t.desc}
                        </div>
                      </div>
                      {active ? <Check className="h-3.5 w-3.5 shrink-0 text-[var(--primary)]" /> : null}
                    </button>
                  );
                })}
              </div>
            ) : null}
          </div>

          <button
            type="button"
            onClick={onOpenArchitecture}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs font-semibold text-[var(--text)] transition hover:bg-[var(--surface-hover)]"
          >
            <BookOpen className="h-3.5 w-3.5 text-[var(--c-link)]" />
            <span>Как устроен</span>
          </button>

          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs font-semibold text-[var(--text-muted)] transition hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
            title="Swagger / OpenAPI спецификация для интеграции с ERP"
          >
            <Code2 className="h-3.5 w-3.5" />
            <span>API</span>
          </a>
        </div>
      </div>
    </header>
  );
}
