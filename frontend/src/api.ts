import type {
  AdminUserItem,
  AuthMeResponse,
  AuthUser,
  CitySuggestion,
  CompareResponse,
  HealthResponse,
  ProgressEvent,
  RfqResponse,
  SearchDetail,
  SearchSummary,
  SourceType,
  SupplierCard,
  SupplierStatus,
} from "./types";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, {
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!resp.ok) {
    const text = await resp.text();
    let message = `HTTP ${resp.status}`;
    if (text) {
      try {
        const parsed = JSON.parse(text) as { detail?: unknown };
        if (typeof parsed.detail === "string" && parsed.detail) {
          message = parsed.detail;
        } else {
          message = text;
        }
      } catch {
        message = text;
      }
    }
    throw new Error(message);
  }
  return (await resp.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/healthz");
}

export function fetchAuthMe(): Promise<AuthMeResponse> {
  return requestJson<AuthMeResponse>("/api/auth/me");
}

export function loginUser(payload: { username: string; password: string }): Promise<{ ok: boolean; user: AuthUser }> {
  return requestJson<{ ok: boolean; user: AuthUser }>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function registerUser(payload: {
  username: string;
  display_name?: string;
  password: string;
}): Promise<{ ok: boolean; user: AuthUser }> {
  return requestJson<{ ok: boolean; user: AuthUser }>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function loginDemo(): Promise<{ ok: boolean; user: AuthUser }> {
  return requestJson<{ ok: boolean; user: AuthUser }>("/api/auth/demo", {
    method: "POST",
  });
}

export function logoutUser(): Promise<{ ok: boolean }> {
  return requestJson<{ ok: boolean }>("/api/auth/logout", {
    method: "POST",
  });
}

export function listAdminUsers(): Promise<{ users: AdminUserItem[]; min_password_len: number }> {
  return requestJson<{ users: AdminUserItem[]; min_password_len: number }>("/api/admin/users");
}

export function createAdminUser(payload: {
  username: string;
  display_name?: string;
  password: string;
}): Promise<{ ok: boolean; user: AdminUserItem }> {
  return requestJson<{ ok: boolean; user: AdminUserItem }>("/api/admin/users", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function setAdminUserActive(userId: string, isActive: boolean): Promise<{ ok: boolean }> {
  return requestJson<{ ok: boolean }>(`/api/admin/users/${encodeURIComponent(userId)}/active`, {
    method: "POST",
    body: JSON.stringify({ is_active: isActive }),
  });
}

export function resetAdminUserPassword(
  userId: string,
  password: string,
): Promise<{ ok: boolean }> {
  return requestJson<{ ok: boolean }>(
    `/api/admin/users/${encodeURIComponent(userId)}/reset-password`,
    {
      method: "POST",
      body: JSON.stringify({ password }),
    },
  );
}

export function suggestCities(q: string): Promise<{ cities: CitySuggestion[] }> {
  return requestJson<{ cities: CitySuggestion[] }>(
    `/api/cities/suggest?q=${encodeURIComponent(q)}`,
  );
}

export function checkSupplierReviews(supplierId: string): Promise<SupplierCard> {
  return requestJson<SupplierCard>(`/api/suppliers/${encodeURIComponent(supplierId)}/reviews`, {
    method: "POST",
  });
}

export function listSearches(): Promise<SearchSummary[]> {
  return requestJson<SearchSummary[]>("/api/searches");
}

export function getSearch(searchId: string): Promise<SearchDetail> {
  return requestJson<SearchDetail>(`/api/searches/${encodeURIComponent(searchId)}`);
}

export function createSearch(payload: {
  category: string;
  city: string;
  requirements: string[];
  sources?: SourceType[];
}): Promise<SearchSummary> {
  return requestJson<SearchSummary>("/api/searches", {
    method: "POST",
    body: JSON.stringify({ ...payload, sync: false }),
  });
}

export function refreshSearch(searchId: string): Promise<SearchSummary> {
  return requestJson<SearchSummary>(`/api/searches/${encodeURIComponent(searchId)}/refresh`, {
    method: "POST",
  });
}

export function patchSupplier(
  supplierId: string,
  payload: { status?: SupplierStatus; notes?: string },
): Promise<SupplierCard> {
  return requestJson<SupplierCard>(`/api/suppliers/${encodeURIComponent(supplierId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function refreshSupplier(supplierId: string): Promise<SupplierCard> {
  return requestJson<SupplierCard>(`/api/suppliers/${encodeURIComponent(supplierId)}/refresh`, {
    method: "POST",
  });
}

export function generateRfq(
  supplierId: string,
  payload: {
    channel: "telegram" | "email";
    company_name?: string;
    volume_and_frequency?: string;
    delivery_address?: string;
    custom_requirements: string[];
  },
): Promise<RfqResponse> {
  return requestJson<RfqResponse>(`/api/suppliers/${encodeURIComponent(supplierId)}/rfq`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function compareSuppliers(supplierIds: string[]): Promise<CompareResponse> {
  return requestJson<CompareResponse>("/api/compare", {
    method: "POST",
    body: JSON.stringify({ supplier_ids: supplierIds }),
  });
}

export function getExportCsvUrl(searchId: string): string {
  return `/api/searches/${encodeURIComponent(searchId)}/export.csv`;
}

export function subscribeSearchStream(
  searchId: string,
  onEvent: (ev: ProgressEvent) => void,
  onDone: () => void,
  onError: (msg: string) => void,
): () => void {
  const es = new EventSource(`/api/searches/${encodeURIComponent(searchId)}/stream`);
  let closed = false;

  const eventTypes: ProgressEvent["event"][] = [
    "discovery_started",
    "discovery_done",
    "site_progress",
    "supplier_ready",
    "dadata_done",
    "complete",
    "error",
  ];

  const handle = (raw: MessageEvent<string>) => {
    if (closed) return;
    try {
      const parsed = JSON.parse(raw.data) as ProgressEvent;
      onEvent(parsed);
      if (parsed.event === "complete" || parsed.event === "error") {
        closed = true;
        es.close();
        if (parsed.event === "error") {
          onError(parsed.message);
        } else {
          onDone();
        }
      }
    } catch {
      // Ignore malformed chunk
    }
  };

  for (const t of eventTypes) {
    es.addEventListener(t, handle as EventListener);
  }

  es.onerror = () => {
    if (!closed) {
      closed = true;
      es.close();
      onError("Соединение с потоком прогресса прервалось. Проверьте результат ниже.");
    }
  };

  return () => {
    closed = true;
    es.close();
  };
}
