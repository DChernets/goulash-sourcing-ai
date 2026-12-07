import { KeyRound, Loader2, ShieldCheck, UserPlus, X } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import {
  createAdminUser,
  listAdminUsers,
  resetAdminUserPassword,
  setAdminUserActive,
} from "../api";
import type { AdminUserItem } from "../types";
import { formatRuDate } from "../utils";
import { PasswordInput } from "./PasswordInput";

interface UsersAdminModalProps {
  open: boolean;
  currentUserId: string;
  onClose: () => void;
}

export function UsersAdminModal({ open, currentUserId, onClose }: UsersAdminModalProps) {
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [minPwLen, setMinPwLen] = useState(8);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [creating, setCreating] = useState(false);

  const [resetTargetId, setResetTargetId] = useState<string | null>(null);
  const [resetPasswordVal, setResetPasswordVal] = useState("");
  const [resetting, setResetting] = useState(false);

  const loadUsers = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listAdminUsers();
      setUsers(data.users);
      setMinPwLen(data.min_password_len);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить пользователей");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    setNotice(null);
    setResetTargetId(null);
    setResetPasswordVal("");
    void loadUsers();
  }, [open]);

  if (!open) return null;

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setCreating(true);
    try {
      await createAdminUser({
        username: username.trim(),
        display_name: displayName.trim() || undefined,
        password,
      });
      setUsername("");
      setDisplayName("");
      setPassword("");
      setNotice("Пользователь создан");
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка создания пользователя");
    } finally {
      setCreating(false);
    }
  };

  const handleToggleActive = async (u: AdminUserItem) => {
    setError(null);
    setNotice(null);
    try {
      await setAdminUserActive(u.id, !u.is_active);
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось изменить статус");
    }
  };

  const handleResetPasswordSubmit = async (u: AdminUserItem) => {
    if (!resetPasswordVal) return;
    setError(null);
    setNotice(null);
    setResetting(true);
    try {
      await resetAdminUserPassword(u.id, resetPasswordVal);
      setNotice(`Пароль для @${u.username} обновлён`);
      setResetTargetId(null);
      setResetPasswordVal("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось обновить пароль");
    } finally {
      setResetting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[var(--overlay)] p-4"
      onClick={onClose}
    >
      <div
        className="flex max-h-[88vh] w-full max-w-3xl flex-col rounded-2xl border border-[var(--card-border)] bg-[var(--card-bg)] text-[var(--text)] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-[var(--card-border)] px-5 py-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[var(--primary)]" />
            <h2 className="text-base font-bold text-[var(--text)]">Пользователи сервиса</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Закрыть управление пользователями"
            className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4 text-xs">
          <form
            onSubmit={handleCreate}
            className="grid grid-cols-1 gap-2 rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-3 sm:grid-cols-12"
          >
            <div className="sm:col-span-3">
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Логин (hr_anna)"
                className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs text-[var(--text)] focus:border-[var(--primary)] focus:outline-none"
              />
            </div>
            <div className="sm:col-span-3">
              <input
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Имя / компания"
                className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs text-[var(--text)] focus:border-[var(--primary)] focus:outline-none"
              />
            </div>
            <div className="sm:col-span-4">
              <PasswordInput
                required
                minLength={minPwLen}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={`Пароль (от ${minPwLen} симв.)`}
                className="rounded-lg border border-[var(--border-strong)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs text-[var(--text)] focus:border-[var(--primary)] focus:outline-none"
              />
            </div>
            <div className="sm:col-span-2">
              <button
                type="submit"
                disabled={creating}
                className="inline-flex w-full items-center justify-center gap-1 rounded-lg bg-[var(--primary)] px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-[var(--primary-hover)] disabled:opacity-50"
              >
                <UserPlus className="h-3.5 w-3.5" />
                <span>Добавить</span>
              </button>
            </div>
          </form>

          {error ? <div className="font-medium text-[var(--c-red)]">{error}</div> : null}
          {notice ? <div className="font-medium text-[var(--c-green)]">{notice}</div> : null}

          {loading ? (
            <div className="flex items-center justify-center gap-2 py-8 text-[var(--text-muted)]">
              <Loader2 className="h-4 w-4 animate-spin text-[var(--primary)]" />
              <span>Загружаем аккаунты...</span>
            </div>
          ) : (
            <div className="divide-y divide-[var(--card-border)] rounded-xl border border-[var(--card-border)]">
              {users.map((u) => (
                <div key={u.id} className="px-4 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-[var(--text)]">{u.display_name}</span>
                        <span className="text-[var(--text-muted)]">@{u.username}</span>
                        {u.is_admin ? (
                          <span className="rounded bg-[var(--primary-soft)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--c-link)]">
                            Админ
                          </span>
                        ) : u.is_demo ? (
                          <span className="rounded bg-[var(--surface)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--text-muted)]">
                            Демо
                          </span>
                        ) : null}
                        {!u.is_active ? (
                          <span className="rounded bg-[var(--badge-red-bg)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--c-red)]">
                            Отключён
                          </span>
                        ) : null}
                      </div>
                      <div className="mt-0.5 text-[11px] text-[var(--text-dim)]">
                        Поисков: <span className="mono-nums">{u.searches_count}</span> · создан{" "}
                        {formatRuDate(u.created_at)}
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          if (resetTargetId === u.id) {
                            setResetTargetId(null);
                            setResetPasswordVal("");
                          } else {
                            setResetTargetId(u.id);
                            setResetPasswordVal("");
                          }
                        }}
                        className="inline-flex items-center gap-1 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-2.5 py-1 font-medium text-[var(--text)] hover:bg-[var(--surface-hover)]"
                      >
                        <KeyRound className="h-3 w-3" />
                        <span>Пароль</span>
                      </button>
                      {!u.is_admin && u.id !== currentUserId ? (
                        <button
                          type="button"
                          onClick={() => void handleToggleActive(u)}
                          className="rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-2.5 py-1 font-medium text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
                        >
                          {u.is_active ? "Отключить" : "Включить"}
                        </button>
                      ) : null}
                    </div>
                  </div>

                  {resetTargetId === u.id ? (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        void handleResetPasswordSubmit(u);
                      }}
                      className="mt-2.5 flex flex-wrap items-center gap-2 rounded-lg border border-[var(--card-border)] bg-[var(--surface)] p-2"
                    >
                      <PasswordInput
                        wrapperClassName="min-w-[200px] flex-1"
                        required
                        minLength={minPwLen}
                        value={resetPasswordVal}
                        onChange={(e) => setResetPasswordVal(e.target.value)}
                        placeholder={`Новый пароль для @${u.username} (от ${minPwLen} симв.)`}
                        className="rounded-md border border-[var(--border-strong)] bg-[var(--card-bg)] px-2.5 py-1.5 text-xs text-[var(--text)] focus:border-[var(--primary)] focus:outline-none"
                      />
                      <button
                        type="submit"
                        disabled={resetting}
                        className="rounded-md bg-[var(--primary)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--primary-hover)] disabled:opacity-50"
                      >
                        Сохранить
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setResetTargetId(null);
                          setResetPasswordVal("");
                        }}
                        className="rounded-md px-2.5 py-1.5 text-xs text-[var(--text-muted)] hover:bg-[var(--veil)]"
                      >
                        Отмена
                      </button>
                    </form>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
