/*
 * Typed client for the FLEX API.
 *
 * The session token is held in memory only. Putting it in localStorage would
 * leave a reviewer's session readable by any script that manages to run on the
 * page, and these sessions can reach unpublished screening data.
 */

export interface MoleculeSummary {
  analysis_id: string;
  smiles_canonical: string;
  origin: "seed" | "generated";
  electrolyte_family: string | null;
  mw: number | null;
  n_fluorine: number | null;
}

export interface ClusterSummary {
  cluster_label: number;
  size: number;
  mean_n_fluorine: number | null;
  mean_mw: number | null;
  is_noise: boolean;
}

export interface SpaceVersion {
  name: string;
  method: string;
  n_molecules: number | null;
  n_clusters: number | null;
  source_sha256: string | null;
}

export interface Session {
  handle: string;
  role: string;
  expires_at: string;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

let token: string | null = null;

export function clearToken(): void {
  token = null;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(path, { ...init, headers });
  if (response.status === 204) return undefined as T;
  const body = await response.text();
  if (!response.ok) {
    let detail = response.statusText;
    try {
      detail = (JSON.parse(body) as { detail?: string }).detail ?? detail;
    } catch {
      // Non-JSON error body; keep the status text.
    }
    throw new ApiError(detail, response.status);
  }
  return JSON.parse(body) as T;
}

export async function login(handle: string, password: string): Promise<Session> {
  const result = await request<Session & { token: string }>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ handle, password }),
  });
  token = result.token;
  return { handle: result.handle, role: result.role, expires_at: result.expires_at };
}

export async function logout(): Promise<void> {
  try {
    await request<void>("/api/auth/logout", { method: "POST" });
  } finally {
    clearToken();
  }
}

export function listSpaces(): Promise<SpaceVersion[]> {
  return request<SpaceVersion[]>("/api/spaces");
}

export function listClusters(space: string): Promise<ClusterSummary[]> {
  return request<ClusterSummary[]>(`/api/spaces/${encodeURIComponent(space)}/clusters`);
}

export function listMolecules(params: {
  origin?: "seed" | "generated";
  family?: string;
  minFluorine?: number;
  q?: string;
  limit?: number;
}): Promise<MoleculeSummary[]> {
  const search = new URLSearchParams();
  if (params.origin) search.set("origin", params.origin);
  if (params.family) search.set("family", params.family);
  if (params.minFluorine !== undefined) search.set("min_fluorine", String(params.minFluorine));
  if (params.q) search.set("q", params.q);
  search.set("limit", String(params.limit ?? 50));
  return request<MoleculeSummary[]>(`/api/molecules?${search.toString()}`);
}
