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

export interface ProjectionPoint {
  analysis_id: string;
  x: number;
  y: number;
  cluster_label: number;
  electrolyte_family: string | null;
}

export interface MoleculeDetail extends MoleculeSummary {
  name: string | null;
  formula: string | null;
  n_atoms: number | null;
  n_heavy_atoms: number | null;
  n_oxygen: number | null;
  n_nitrogen: number | null;
  n_sulfur: number | null;
  formal_charge: number | null;
  verified_by: string | null;
  roles: string | null;
  doi_count: number | null;
  /** Semicolon-separated DOIs. Seed molecules only. */
  dois: string | null;
}

export interface DftLabel {
  dft_status: string | null;
  homo_ev: number | null;
  lumo_ev: number | null;
  gap_ev: number | null;
  dipole_debye: number | null;
  esp_min_kcal_mol: number | null;
  esp_max_kcal_mol: number | null;
  esp_variance: number | null;
  volume_ang3: number | null;
  source_export: string | null;
}

export interface ReviewRound {
  name: string;
  /** Requested by the public results page and released only after unblinding. */
  published_name?: string;
  target_id: string | null;
  blinded: boolean;
  is_open: boolean;
}

/**
 * What a reviewer sees: the structure, without the provenance. The protocol
 * blinds origin, role labels, analysis ID, and sampling reason - not the molecule
 * itself, which is needed to score it at all. CAS/CID describe that visible
 * structure without revealing how it entered the review pool.
 */
export interface BlindReviewItem {
  blind_label: string;
  smiles_canonical: string;
  cas: string | null;
  pubchem_cid: string | null;
  pubchem_match_scope: string | null;
  electrolyte_family: string | null;
  mw: number | null;
  formula: string | null;
  n_heavy_atoms: number | null;
  n_fluorine: number | null;
  n_oxygen: number | null;
  n_nitrogen: number | null;
  n_sulfur: number | null;
  dft: DftLabel | null;
}

export interface ItemAggregate {
  blind_label: string;
  published_name?: string;
  /** Present only once the round is unblinded. */
  analysis_id: string | null;
  n_reviewers: number;
  mean_plausibility: number | null;
  mean_oxidative_stability: number | null;
  mean_interphase_forming: number | null;
  mean_synthetic_accessibility: number | null;
  mean_safety_concern: number | null;
  mean_overall_priority: number | null;
  accept: number;
  reject: number;
  uncertain: number;
  withheld: boolean;
}

export interface ReviewResults {
  round: string;
  blinded: boolean;
  is_open: boolean;
  n_items: number;
  n_reviewers_submitted: number;
  min_reviewers_for_release: number;
  items: ItemAggregate[];
}

export interface ReviewerScoreCell {
  reviewer: string;
  plausibility: number | null;
  oxidative_stability: number | null;
  interphase_forming: number | null;
  synthetic_accessibility: number | null;
  safety_concern: number | null;
  overall_priority: number | null;
  decision: string;
  notes: string | null;
}

export interface ReviewerSummary {
  reviewer: string;
  n_scored: number;
  mean_overall_priority: number | null;
  accept: number;
  reject: number;
  uncertain: number;
}

export interface ReviewByReviewer {
  round: string;
  reviewers: ReviewerSummary[];
  items: { blind_label: string; scores: ReviewerScoreCell[] }[];
}

export interface ScoreSubmission {
  blind_label: string;
  plausibility?: number | null;
  oxidative_stability?: number | null;
  interphase_forming?: number | null;
  synthetic_accessibility?: number | null;
  safety_concern?: number | null;
  overall_priority?: number | null;
  decision: "accept" | "reject" | "uncertain";
  notes?: string | null;
}

export interface ScoreOut extends Omit<ScoreSubmission, "decision"> {
  decision: string;
  submitted_at: string;
}

export interface SpaceSummary {
  name: string;
  method: string;
  n_molecules: number | null;
  n_clusters: number | null;
  n_noise: number;
  noise_fraction: number;
  n_seed: number;
  n_generated: number;
}

export interface FamilyCount {
  electrolyte_family: string | null;
  count: number;
}

export interface GraphTerm {
  kind: "target" | "descriptor";
  name: string;
  n_documents: number;
}

export interface GraphLink {
  target: string;
  descriptor: string;
  n_documents: number;
}

export interface GraphSummary {
  n_documents: number;
  n_targets: number;
  n_descriptors: number;
  n_links: number;
  n_structure_insights: number;
  min_term_documents: number;
  min_link_documents: number;
  dropped_target_terms: number;
  dropped_descriptor_terms: number;
}

export interface StructureInsight {
  structural_feature: string;
  effect_on_property: string | null;
  evidence: string | null;
  doi: string | null;
  application: string | null;
  electrolyte_type: string | null;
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

/* Where the API lives.
 *
 * Empty in development, so every path stays relative and Vite's proxy serves the
 * browser one origin. Set VITE_API_BASE at build time when the frontend is hosted
 * apart from the API - GitHub Pages, for instance, has no proxy, and a relative
 * /api/... would resolve against the Pages domain and 404.
 *
 * The base is baked in at build time rather than read at runtime because a static
 * host has nothing to read it from. Changing where the API lives means rebuilding.
 */
const API_BASE = (import.meta.env.VITE_API_BASE ?? "").replace(/\/$/, "");

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

let token: string | null = null;

function clearToken(): void {
  token = null;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(apiUrl(path), { ...init, headers });
  if (response.status === 204) return undefined as T;
  const body = await response.text();
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const parsed = JSON.parse(body) as { detail?: unknown };
      if (typeof parsed.detail === "string") {
        detail = parsed.detail;
      } else if (Array.isArray(parsed.detail)) {
        detail = parsed.detail
          .map((entry) => {
            if (!entry || typeof entry !== "object") return String(entry);
            const item = entry as { loc?: unknown[]; msg?: unknown; type?: unknown };
            const field = item.loc?.at(-1);
            if (field === "handle" && item.type === "string_pattern_mismatch") {
              return "Handle must start with a letter or number and use only letters, numbers, - and _.";
            }
            if (field === "handle" && item.type === "string_too_short") {
              return "Handle must contain at least 2 characters.";
            }
            if (field === "password" && item.type === "string_too_short") {
              return "Password must be at least 12 characters.";
            }
            return `${field ? `${String(field)}: ` : ""}${String(item.msg ?? "invalid value")}`;
          })
          .join("; ");
      }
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
    body: JSON.stringify({ handle: handle.trim().toLowerCase(), password }),
  });
  token = result.token;
  return { handle: result.handle, role: result.role, expires_at: result.expires_at };
}

export function registrationStatus(): Promise<{ enabled: boolean }> {
  return request<{ enabled: boolean }>("/api/auth/registration");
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


export function listPoints(space: string, limit = 30000): Promise<ProjectionPoint[]> {
  return request<ProjectionPoint[]>(
    `/api/spaces/${encodeURIComponent(space)}/points?limit=${limit}`,
  );
}

export function getMolecule(analysisId: string): Promise<MoleculeDetail> {
  return request<MoleculeDetail>(`/api/molecules/${encodeURIComponent(analysisId)}`);
}

export function getMoleculeDft(analysisId: string): Promise<DftLabel> {
  return request<DftLabel>(`/api/molecules/${encodeURIComponent(analysisId)}/dft`);
}

export function listRounds({ publishedNames = false } = {}): Promise<ReviewRound[]> {
  return request<ReviewRound[]>(`/api/review/rounds${publishedNames ? "?published_names=true" : ""}`);
}

export function listRoundItems(round: string): Promise<BlindReviewItem[]> {
  return request<BlindReviewItem[]>(`/api/review/rounds/${encodeURIComponent(round)}/items`);
}

export function listMyScores(round: string): Promise<ScoreOut[]> {
  return request<ScoreOut[]>(`/api/review/rounds/${encodeURIComponent(round)}/my-scores`);
}

export function submitScore(round: string, payload: ScoreSubmission): Promise<ScoreOut> {
  return request<ScoreOut>(`/api/review/rounds/${encodeURIComponent(round)}/scores`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function spaceSummary(space: string): Promise<SpaceSummary> {
  return request<SpaceSummary>(`/api/spaces/${encodeURIComponent(space)}/summary`);
}

export function listFamilies(space: string): Promise<FamilyCount[]> {
  return request<FamilyCount[]>(`/api/spaces/${encodeURIComponent(space)}/families`);
}

export function reviewResults(round: string): Promise<ReviewResults> {
  return request<ReviewResults>(`/api/review/rounds/${encodeURIComponent(round)}/results`);
}

export function reviewByReviewer(round: string): Promise<ReviewByReviewer> {
  return request<ReviewByReviewer>(
    `/api/review/rounds/${encodeURIComponent(round)}/by-reviewer`,
  );
}

/** Structure images are plain URLs so the browser can cache them. */
export function moleculeStructureUrl(analysisId: string, width = 320, height = 240): string {
  return apiUrl(
    `/api/molecules/${encodeURIComponent(analysisId)}/structure.svg?width=${width}&height=${height}`,
  );
}

/**
 * Fetch an authenticated SVG and hand back an object URL.
 *
 * The blinded structure endpoint needs the Authorization header, which an
 * `<img src>` cannot send, so the bytes are fetched and wrapped. Using an object
 * URL in an `<img>` rather than injecting the markup keeps the SVG sandboxed -
 * an `<img>` will not run script inside it. Callers must revoke the URL.
 */
export async function fetchStructure(path: string): Promise<string> {
  const headers = new Headers();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(apiUrl(path), { headers });
  if (!response.ok) throw new ApiError(response.statusText, response.status);
  return URL.createObjectURL(await response.blob());
}

export function graphSummary(): Promise<GraphSummary> {
  return request<GraphSummary>("/api/graph/summary");
}

export function graphTerms(kind: "target" | "descriptor", limit = 25): Promise<GraphTerm[]> {
  return request<GraphTerm[]>(`/api/graph/terms?kind=${kind}&limit=${limit}`);
}

export function graphLinks(
  params: { target?: string; descriptor?: string; limit?: number } = {},
): Promise<GraphLink[]> {
  const search = new URLSearchParams();
  if (params.target) search.set("target", params.target);
  if (params.descriptor) search.set("descriptor", params.descriptor);
  search.set("limit", String(params.limit ?? 60));
  return request<GraphLink[]>(`/api/graph/links?${search.toString()}`);
}

export function structureInsights(
  params: { q?: string; doi?: string; limit?: number } = {},
): Promise<StructureInsight[]> {
  const search = new URLSearchParams();
  if (params.q) search.set("q", params.q);
  if (params.doi) search.set("doi", params.doi);
  search.set("limit", String(params.limit ?? 40));
  return request<StructureInsight[]>(`/api/graph/insights?${search.toString()}`);
}

export interface ConceptLink {
  concept: string;
  property: string;
  n_papers: number;
  direction: string;
  raises: number;
  lowers: number;
}

export interface ConceptNode {
  name: string;
  kind: string;
  n_papers: number;
  n_edges: number;
}

export interface ConceptGraphData {
  nodes: ConceptNode[];
  edges: ConceptLink[];
}

export function conceptGraph(): Promise<ConceptGraphData> {
  return request<ConceptGraphData>("/api/graph/concepts/graph");
}

export interface Account {
  handle: string;
  display_name: string | null;
  role: string;
  status: string;
  created_at: string;
  decided_at: string | null;
  decided_by: string | null;
}

export function register(body: {
  handle: string;
  display_name?: string;
  password: string;
  invite_code: string;
}): Promise<Account> {
  return request<Account>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function listAccounts(): Promise<Account[]> {
  return request<Account[]>("/api/accounts");
}

export function ruleOnAccount(
  handle: string,
  decision: "approve" | "reject" | "disable" | "promote" | "demote",
): Promise<Account> {
  return request<Account>(`/api/accounts/${encodeURIComponent(handle)}/${decision}`, {
    method: "POST",
  });
}
