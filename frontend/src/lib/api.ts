export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
).replace(/\/$/, "");

export type UserRole = "admin" | "inventory_manager" | "analyst";

export interface AuthActor {
  actor_id: string;
  actor_type: "human" | "agent";
  identifier: string;
  role: UserRole;
  display_name: string;
}

export interface AuthSession {
  token: string;
  email: string;
  fullName: string;
  role: UserRole;
}

export interface ProductItem {
  id: number;
  sku: string;
  name: string;
  category: string;
  unit_price: number;
  cost_price: number;
  reorder_threshold: number;
  is_active: boolean;
  quantity_on_hand: number;
  reserved_quantity: number;
  available_quantity: number;
  warehouse_location: string;
  low_stock: boolean;
  last_restocked_at: string | null;
  updated_at: string | null;
}

export interface DashboardSpec {
  chart_type: "bar" | "line" | "pie" | "area";
  title: string;
  explanation?: string;
  metric: string;
  x_key: string;
  y_keys: string[];
  labels: string[];
  data: Array<Record<string, string | number>>;
  summary: {
    point_count: number;
    total_revenue_in_view: number;
  };
}

export interface PromptResponse {
  status: string;
  action_type: "db_crud" | "file_action" | "dashboard_spec";
  crud_operation?: "create" | "read" | "update" | "delete";
  summary: string;
  requires_confirmation?: boolean;
  confirmation_message?: string;
  pending_action?: Record<string, unknown>;
  count?: number;
  items?: ProductItem[];
  item?: ProductItem;
  sku?: string;
  file_action?: {
    format: "xlsx" | "csv";
    filename: string;
    download_url: string;
    row_count: number;
  };
  dashboard_spec?: DashboardSpec;
  actor?: AuthActor;
}

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

async function parseErrorDetail(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    if (data?.detail) return JSON.stringify(data.detail);
    return res.statusText || "Request failed";
  } catch {
    return res.statusText || `HTTP ${res.status}`;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { token?: string; agentApiKey?: string } = {}
): Promise<T> {
  const { token, agentApiKey, headers, ...rest } = options;
  const finalHeaders = new Headers(headers || {});

  if (!(rest.body instanceof FormData) && !finalHeaders.has("Content-Type")) {
    finalHeaders.set("Content-Type", "application/json");
  }
  if (token) {
    finalHeaders.set("Authorization", `Bearer ${token}`);
  }
  if (agentApiKey) {
    finalHeaders.set("X-Agent-API-Key", agentApiKey);
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    headers: finalHeaders,
  });

  if (!res.ok) {
    const detail = await parseErrorDetail(res);
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as T;
}

export async function downloadAuthenticatedFile(
  path: string,
  token: string,
  fallbackFilename: string
): Promise<void> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!res.ok) {
    const detail = await parseErrorDetail(res);
    throw new ApiError(res.status, detail);
  }

  const blob = await res.blob();
  const disposition = res.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename="?([^"]+)"?/i);
  const filename = match?.[1] || fallbackFilename;

  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
