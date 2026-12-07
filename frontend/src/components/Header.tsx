import {
  BookOpen,
  Check,
  ChevronDown,
  Code2,
  LogOut,
  Palette,
  Plus,
  Users,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { APP_THEMES, type AppTheme } from "../themes";
import type { AuthUser, HealthResponse } from "../types";

interface HeaderProps {
  health: HealthResponse | null;
  user: AuthUser;
  theme: AppTheme["key"];
  onChangeTheme: (theme: AppTheme["key"]) => void;
  onNewSearch: () => void;
  onOpenArchitecture: () => void;
  onOpenUsersAdmin: () => void;
  onLogout: () => void;
}

export function Header({
  user,
  theme,
  onChangeTheme,
  onNewSearch,
  onOpenArchitecture,
  onOpenUsersAdmin,
  onLogout,
}: HeaderProps) {
  const [themeMenuOpen, setThemeMenuOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const userMenuRef = useRef<HTMLDivElement>(null);

  const currentTheme = APP_THEMES.find((t) => t.key === theme) || APP_THEMES[0];

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setThemeMenuOpen(false);
      }
      if (userMenuRef.current && !userMenuRef.current.contains(e.target as Node)) {
        setUserMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setThemeMenuOpen(false);
        setUserMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  return (
    <header className="sticky top-0 z-40 border-b border-[var(--card-border)] bg-[var(--header-bg)]">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
        <button
          type="button"
          onClick={onNewSearch}
          title="Перейти к новому поиску"
          className="flex items-center gap-2.5 text-left transition hover:opacity-85"
        >
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[var(--primary)] text-xs font-bold text-white">
            G
          </div>
          <div className="flex items-baseline gap-1.5">
            <span className="text-sm font-bold tracking-tight text-[var(--text)]">Goulash</span>
            <span className="hidden text-xs text-[var(--text-dim)] sm:inline">/ Поставщики</span>
          </div>
        </button>

        <div className="flex items-center gap-1 sm:gap-2">
          <div className="relative" ref={menuRef}>
            <button
              type="button"
              onClick={() => setThemeMenuOpen((v) => !v)}
              aria-haspopup="listbox"
              aria-expanded={themeMenuOpen}
              title={`Тема оформления: ${currentTheme.label}`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs font-medium text-[var(--text)] transition hover:bg-[var(--surface-hover)]"
            >
              <span
                className="inline-block h-3 w-3 shrink-0 rounded-full border border-[var(--border-strong)]"
                style={{ backgroundColor: currentTheme.color }}
              />
              <Palette className="h-3.5 w-3.5 text-[var(--text-muted)] sm:hidden" />
              <span className="hidden sm:inline">{currentTheme.label}</span>
              <ChevronDown className="h-3 w-3 text-[var(--text-dim)]" />
            </button>

            {themeMenuOpen ? (
              <div
                role="listbox"
                aria-label="Выбор цветовой темы"
                className="absolute right-0 top-full z-50 mt-1.5 w-56 rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)] p-1.5 shadow-[0_12px_28px_var(--shadow)]"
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
                      className={`flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-xs transition hover:bg-[var(--veil)] ${
                        active
                          ? "bg-[var(--veil)] font-semibold text-[var(--text)]"
                          : "text-[var(--text)]"
                      }`}
                    >
                      <span
                        className="inline-block h-3 w-3 shrink-0 rounded-full border border-[var(--border-strong)]"
                        style={{ backgroundColor: t.color }}
                      />
                      <span className="flex-1 truncate">{t.label}</span>
                      {active ? (
                        <Check className="h-3.5 w-3.5 shrink-0 text-[var(--primary)]" />
                      ) : null}
                    </button>
                  );
                })}
              </div>
            ) : null}
          </div>

          <button
            type="button"
            onClick={onOpenArchitecture}
            className="hidden items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-[var(--text-muted)] transition hover:bg-[var(--veil)] hover:text-[var(--text)] sm:inline-flex"
          >
            <BookOpen className="h-3.5 w-3.5" />
            <span>О сервисе</span>
          </button>

          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            className="hidden items-center gap-1 rounded-lg px-2 py-1.5 text-xs font-medium text-[var(--text-muted)] transition hover:bg-[var(--veil)] hover:text-[var(--text)] sm:inline-flex"
            title="Swagger / OpenAPI для интеграции с ERP"
          >
            <Code2 className="h-3.5 w-3.5" />
            <span>API</span>
          </a>

          <div className="relative" ref={userMenuRef}>
            <button
              type="button"
              onClick={() => setUserMenuOpen((v) => !v)}
              aria-haspopup="menu"
              aria-expanded={userMenuOpen}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs font-medium text-[var(--text)] transition hover:bg-[var(--surface-hover)]"
            >
              <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[var(--primary-soft)] text-[10px] font-bold text-[var(--c-link)]">
                {user.display_name.slice(0, 1).toUpperCase()}
              </span>
              <span className="max-w-[96px] truncate sm:max-w-[140px]">{user.display_name}</span>
              <ChevronDown className="h-3 w-3 text-[var(--text-dim)]" />
            </button>

            {userMenuOpen ? (
              <div
                role="menu"
                className="absolute right-0 top-full z-50 mt-1.5 w-56 rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)] p-1.5 text-xs shadow-[0_12px_28px_var(--shadow)]"
              >
                <div className="border-b border-[var(--card-border)] px-2.5 py-2">
                  <div className="truncate font-semibold text-[var(--text)]">{user.display_name}</div>
                  <div className="truncate text-[11px] text-[var(--text-dim)]">
                    @{user.username}
                    {user.is_admin ? " · Админ" : user.is_demo ? " · Демо-режим" : ""}
                  </div>
                </div>

                <div className="mt-1 space-y-0.5">
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setUserMenuOpen(false);
                      onNewSearch();
                    }}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[var(--text)] hover:bg-[var(--veil)]"
                  >
                    <Plus className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                    <span>Новый поиск</span>
                  </button>

                  {user.is_admin ? (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setUserMenuOpen(false);
                        onOpenUsersAdmin();
                      }}
                      className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[var(--text)] hover:bg-[var(--veil)]"
                    >
                      <Users className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                      <span>Пользователи</span>
                    </button>
                  ) : null}

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setUserMenuOpen(false);
                      onOpenArchitecture();
                    }}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[var(--text)] hover:bg-[var(--veil)] sm:hidden"
                  >
                    <BookOpen className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                    <span>О сервисе</span>
                  </button>

                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setUserMenuOpen(false);
                      onLogout();
                    }}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[var(--c-red)] hover:bg-[var(--veil)]"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    <span>Выйти</span>
                  </button>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </header>
  );
}
