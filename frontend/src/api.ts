export interface StatRange {
  min: number | null
  median: number | null
  max: number | null
}

export interface ProjectSummary {
  project_id: string
  name: string
  city: string | null
  micro_market: string | null
  year: number | null
  typology: string | null
  developer: string | null
  architect: string | null
  floors_count: number | null
  typical_floor_id: string | null
  typical_efficiency_pct: number | null
  typical_core_ratio_pct: number | null
  typical_corridor_ratio_pct: number | null
  typical_units_per_lift: number | null
  qa_image_path: string | null
  unit_mix: Record<string, number>
  qa_status: 'PASS' | 'WARN' | 'FAIL'
  warning_count: number
  ingested_at: string
}

export interface OverviewResponse {
  compiled_dir: string
  db_path: string
  projects_count: number
  units_count: number
  qa_counts: { PASS: number; WARN: number; FAIL: number }
  portfolio_summary: {
    typical_floorplates: number
    typical_units: number
    floor_efficiency_pct: StatRange
    core_ratio_pct: StatRange
    corridor_ratio_pct: StatRange
    loading_pct: StatRange
  }
  projects: ProjectSummary[]
}

export interface UnitRow extends Record<string, unknown> {
  unit_id: string
  project_id: string
  project_name: string
  city: string | null
  year: number | null
  floor_id: string
  level_label: string
  label: string
  bhk: number | null
  is_corner_unit: boolean
  unit_carpet_sqm: number
  unit_carpet_sqft: number
  net_room_area_sqm: number
  balcony_area_sqm: number
  loading_pct: number | null
  floor_efficiency_pct: number | null
  entry_facing: string
  rera_delta_pct: number | null
  vastu_highlights: Record<string, string>
  west_facing_bedrooms: number
  qa_status: 'PASS' | 'WARN' | 'FAIL'
}

export interface RoomDetail extends Record<string, unknown> {
  room_id: string
  raw_label: string
  role: string
  area_sqm: number
  area_sqft: number
  width_m: number
  length_m: number
  aspect_ratio: number
  vastu_quadrant: string
  exterior_faces: string[]
  has_west_exposure: boolean
  has_exterior_wall: boolean
  label_confidence: string
}

export interface UnitDossier {
  unit_id: string
  project_id: string
  project_name: string
  city: string | null
  floor_id: string
  level_label: string
  north_angle_deg: number
  label: string
  bhk: number | null
  is_corner_unit: boolean
  net_room_area_sqm: number
  unit_carpet_sqm: number
  unit_carpet_sqft: number
  declared_rera_carpet_sqm: number | null
  rera_delta_pct: number | null
  balcony_area_sqm: number
  bua_est_sqm: number
  sbua_est_sqm: number
  loading_pct: number | null
  entry_facing: string
  floor_efficiency_pct: number | null
  qa_status: 'PASS' | 'WARN' | 'FAIL'
  rooms: RoomDetail[]
  adjacencies: Array<{ from_room: string; to_room: string; edge_type: string; width_m: number | null }>
  topology_mermaid: string
  project_warnings: Array<{ severity: string; code: string; message: string }>
}

export interface McpConfigResponse {
  compiled_dir: string
  executable: string
  claude_desktop_json: string
  cursor_json: string
  claude_code_cmd: string
  http_serve_cmd: string
  http_url: string
  tools: Array<{ name: string; purpose: string }>
  playbooks?: Array<{ name: string; purpose: string }>
}

export interface ProfileItem {
  profile_name: string
  filename: string
  description: string
  default_units: string
  yaml_content: string
}

export interface BenchmarkGroup extends Record<string, unknown> {
  group: string
  label?: string
  floorplate_count?: number
  unit_count: number
  carpet_sqft?: StatRange
  floor_efficiency_pct?: StatRange
  core_ratio_pct?: StatRange
  corridor_ratio_pct?: StatRange
  loading_pct?: StatRange
  units_per_lift?: StatRange
}

export interface BenchmarkResponse {
  group_by: string
  groups: BenchmarkGroup[]
}

export interface CompareProjectItem {
  project_id: string
  name: string
  city?: string | null
  year?: number | null
  floor_id?: string
  level_label?: string
  gross_area_sqm?: number
  total_unit_carpet_sqm?: number
  floor_efficiency_pct?: number
  core_ratio_pct?: number
  corridor_ratio_pct?: number
  units_count?: number
  lifts_count?: number
  staircases_count?: number
  units_per_lift?: number | null
  avg_loading_pct?: number | null
  corner_unit_pct?: number
  unit_mix?: Record<string, number>
  qa_status?: 'PASS' | 'WARN' | 'FAIL'
  qa_warnings?: Array<{ severity: string; code: string; message: string }>
  error?: string
}

export interface QaAuditItem {
  project_id: string
  name: string
  qa_status: 'PASS' | 'WARN' | 'FAIL'
  warning_count: number
  warnings: Array<{ floor_id: string | null; severity: string; code: string; message: string }>
  floorplates: Array<{ floor_id: string; level_label: string; floor_efficiency_pct: number; qa_image_path: string | null }>
  rera_deltas: Array<{ unit_id: string; label: string; unit_carpet_sqm: number; declared_rera_carpet_sqm: number; rera_delta_pct: number }>
}

export interface NoteHit {
  project_id: string
  project_name: string
  source_file: string
  section: string
  snippet: string
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)
  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (body?.detail) msg = String(body.detail)
    } catch {
      // ignore
    }
    throw new Error(msg)
  }
  return res.json() as Promise<T>
}

export const api = {
  getOverview: () => fetchJson<OverviewResponse>('/api/overview'),
  getMcpConfig: () => fetchJson<McpConfigResponse>('/api/mcp/config'),
  getProfiles: () => fetchJson<ProfileItem[]>('/api/profiles'),
  saveProfile: (profile_name: string, yaml_content: string) =>
    fetchJson<{ saved: boolean; profile_name: string }>('/api/profiles', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ profile_name, yaml_content }),
    }),
  ingestDemo: () =>
    fetchJson<{ ingested_count: number }>('/api/ingest/demo', { method: 'POST' }),
  ingestFolder: (source_path: string, profile: string) =>
    fetchJson<{ ingested_count: number }>('/api/ingest/folder', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source_path, profile }),
    }),
  ingestUpload: (formData: FormData) =>
    fetchJson<{ project_id: string; name: string; qa_status: string }>('/api/ingest/upload', {
      method: 'POST',
      body: formData,
    }),
  deleteProject: (projectId: string) =>
    fetchJson<{ deleted: boolean }>(`/api/projects/${encodeURIComponent(projectId)}`, {
      method: 'DELETE',
    }),
  getUnits: (params: URLSearchParams) => fetchJson<UnitRow[]>(`/api/units?${params.toString()}`),
  getUnitDossier: (unitId: string) => fetchJson<UnitDossier>(`/api/units/${encodeURIComponent(unitId)}`),
  getBenchmark: (groupBy: string) =>
    fetchJson<BenchmarkResponse>(`/api/benchmark?group_by=${encodeURIComponent(groupBy)}`),
  compareProjects: (ids: string[]) =>
    fetchJson<{ compared_count: number; projects: CompareProjectItem[] }>(
      `/api/compare?project_ids=${encodeURIComponent(ids.join(','))}`,
    ),
  getQaAudit: () => fetchJson<QaAuditItem[]>('/api/qa'),
  searchNotes: (q: string) => fetchJson<NoteHit[]>(`/api/notes/search?q=${encodeURIComponent(q)}`),
  floorImageUrl: (floorId: string, cacheKey?: number) =>
    `/api/floors/${encodeURIComponent(floorId)}/image${cacheKey ? `?t=${cacheKey}` : ''}`,
}
