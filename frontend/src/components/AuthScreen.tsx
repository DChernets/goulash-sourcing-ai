import { Check, ChevronDown, Loader2, Palette, Sparkles } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { loginDemo, loginUser, registerUser } from "../api";
import { APP_THEMES, type AppTheme } from "../themes";
import type { AuthUser } from "../types";
import { PasswordInput } from "./PasswordInput";

interface AuthScreenProps {
  minPasswordLen: number;
  demoEnabled: boolean;
  theme: AppTheme["key"];
  onChangeTheme: (theme: AppTheme["key"]) => void;
  onAuthenticated: (user: AuthUser) => void;
}

export function AuthScreen({
  minPasswordLen,
  demoEnabled,
  theme,
  onChangeTheme,
  onAuthenticated,
}: AuthScreenProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [demoLoading, setDemoLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [themeMenuOpen, setThemeMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const currentTheme = APP_THEMES.find((t) => t.key === theme) || APP_THEMES[0];

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setThemeMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting || demoLoading) return;
    setError(null);
    setSubmitting(true);
    try {
      const res =
        mode === "login"
          ? await loginUser({ username: username.trim(), password })
          : await registerUser({
              username: username.trim(),
              display_name: displayName.trim() || undefined,
              password,
            });
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка входа");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDemoLogin = async () => {
    if (submitting || demoLoading) return;
    setError(null);
    setDemoLoading(true);
    try {
      const res = await loginDemo();
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось войти в демо-режим");
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center bg-[var(--bg)] px-4 py-8 text-[var(--text)]">
      <div className="absolute top-4 right-4" ref={menuRef}>
        <button
          type="button"
          onClick={() => setThemeMenuOpen((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs font-medium text-[var(--text)] hover:bg-[var(--surface-hover)]"
        >
          <span
            className="inline-block h-3 w-3 rounded-full border border-[var(--border-strong)]"
            style={{ backgroundColor: currentTheme.color }}
          />
          <Palette className="h-3.5 w-3.5 text-[var(--text-muted)] sm:hidden" />
          <span className="hidden sm:inline">{currentTheme.label}</span>
          <ChevronDown className="h-3 w-3 text-[var(--text-dim)]" />
        </button>

        {themeMenuOpen ? (
          <div className="absolute right-0 top-full z-50 mt-1.5 w-52 rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)] p-1.5 shadow-[0_12px_28px_var(--shadow)]">
            {APP_THEMES.map((t) => (
              <button
                key={t.key}
                type="button"
                onClick={() => {
                  onChangeTheme(t.key);
                  setThemeMenuOpen(false);
                }}
                className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-xs hover:bg-[var(--veil)]"
              >
                <span
                  className="inline-block h-3 w-3 rounded-full border border-[var(--border-strong)]"
                  style={{ backgroundColor: t.color }}
                />
                <span className="flex-1">{t.label}</span>
                {t.key === theme ? <Check className="h-3.5 w-3.5 text-[var(--primary)]" /> : null}
              </button>
            ))}
          </div>
        ) : null}
      </div>

      <div className="surface-card w-full max-w-sm rounded-2xl p-6 sm:p-7">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--primary)] text-sm font-bold text-white">
            G
          </div>
          <div>
            <h1 className="text-base font-bold tracking-tight text-[var(--text)]">
              Goulash · Поставщики
            </h1>
            <p className="text-xs text-[var(--text-muted)]">
              Поиск, проверка ЕГРЮЛ и выбор поставщиков
            </p>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-2 rounded-lg bg-[var(--surface)] p-1 text-xs">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`rounded-md py-1.5 font-semibold transition ${
              mode === "login"
                ? "bg-[var(--card-bg)] text-[var(--text)] shadow-xs"
                : "text-[var(--text-muted)] hover:text-[var(--text)]"
            }`}
          >
            Вход
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setError(null);
            }}
            className={`rounded-md py-1.5 font-semibold transition ${
              mode === "register"
                ? "bg-[var(--card-bg)] text-[var(--text)] shadow-xs"
                : "text-[var(--text-muted)] hover:text-[var(--text)]"
            }`}
          >
            Регистрация
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3">
          <div>
            <label
              htmlFor="auth-username"
              className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
            >
              Логин
            </label>
            <input
              id="auth-username"
              name="username"
              type="text"
              autoComplete="username"
              autoCapitalize="none"
              required
              autoFocus
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="ivan.ivanov"
              className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:bg-[var(--card-bg)] focus:outline-none"
            />
          </div>

          {mode === "register" ? (
            <div>
              <label
                htmlFor="auth-display-name"
                className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
              >
                Имя или компания (необязательно)
              </label>
              <input
                id="auth-display-name"
                name="display_name"
                type="text"
                maxLength={64}
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Сеть доставки"
                className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:bg-[var(--card-bg)] focus:outline-none"
              />
            </div>
          ) : null}

          <div>
            <label
              htmlFor="auth-password"
              className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
            >
              Пароль
            </label>
            <PasswordInput
              id="auth-password"
              name="password"
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              required
              minLength={mode === "register" ? minPasswordLen : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={
                mode === "register" ? `Минимум ${minPasswordLen} символов` : "••••••••"
              }
              className="rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:bg-[var(--card-bg)] focus:outline-none"
            />
          </div>

          {error ? (
            <div role="alert" className="text-xs font-medium text-[var(--c-red)]">
              {error}
            </div>
          ) : null}

          <button
            type="submit"
            disabled={submitting || demoLoading}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[var(--primary)] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[var(--primary-hover)] disabled:opacity-50"
          >
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            <span>{mode === "login" ? "Войти" : "Создать аккаунт"}</span>
          </button>
        </form>

        {demoEnabled ? (
          <div className="mt-5 border-t border-[var(--card-border)] pt-4">
            <button
              type="button"
              disabled={submitting || demoLoading}
              onClick={() => void handleDemoLogin()}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-4 py-2 text-xs font-semibold text-[var(--text)] transition hover:bg-[var(--surface-hover)] disabled:opacity-50"
            >
              {demoLoading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--primary)]" />
              ) : (
                <Sparkles className="h-3.5 w-3.5 text-[var(--primary)]" />
              )}
              <span>Войти в демо-аккаунт</span>
            </button>
            <p className="mt-1.5 text-center text-[11px] text-[var(--text-dim)]">
              В демо-базе уже есть 4 готовых поиска HoReCa
            </p>
          </div>
        ) : null}
      </div>
    </div>
  );
}
