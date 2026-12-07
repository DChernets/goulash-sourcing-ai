import type {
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
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(text || `HTTP ${resp.status}`);
  }
  return (await resp.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/healthz");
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
