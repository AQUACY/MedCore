const ACCESS = 'medcore_knowledge_access_token'
const REFRESH = 'medcore_knowledge_refresh_token'

export type Role = { id: number; code: string; name: string }

export type KnowledgeUser = {
  id: number
  email: string
  username: string
  full_name: string
  phone?: string | null
  department_id: number | null
  facility_id: number | null
  permissions: string[]
  roles: Role[]
  department?: { id: number; code: string; name: string } | null
  facility?: { id: number; code: string; name: string; document_prefix: string } | null
}

export type DocumentListItem = {
  document_ref: string
  title: string
  document_type: string
  department: string
  classification: string
  lifecycle_state: string
  version: string | null
  effective_date: string | null
  next_review_date: string | null
  owner_name: string | null
  snippet?: string | null
  file?: string | null
  page?: number | null
  section?: string | null
}

export type SearchHit = {
  document_id: string
  title: string
  version: string | null
  status: string
  effective_date: string | null
  department: string
  document_type: string
  classification: string
  owner_name: string | null
  next_review_date: string | null
  relevance: number
  source: { section: string | null; page: number | null; file: string | null; paragraph: string | null } | null
  snippet: string | null
}

export type SearchOut = {
  items: SearchHit[]
  total: number
  page: number
  page_size: number
  facets: { department: { value: string; count: number }[]; type: { value: string; count: number }[] }
  semantic_available: boolean
}

export type WorkflowStage = {
  id: number
  name: string
  position: number
  status: string
  assigned_to: string | null
  can_act: boolean
}

export type Evidence = {
  actor_name: string | null
  actor_role: string | null
  action: string
  comment: string | null
  version_label: string
  occurred_at: string | null
}

export type DocumentDetail = {
  document_ref: string
  title: string
  subtitle: string | null
  description: string | null
  document_type: string
  department: string
  department_code: string
  facility_prefix: string
  classification: string
  visibility_scope?: string
  lifecycle_state: string
  owner_name: string | null
  author_name: string | null
  review_period_months: number | null
  next_review_date: string | null
  keywords: string | null
  tags: string | null
  current_version: { version_label: string; lifecycle_state: string; effective_date: string | null } | null
  latest_version: {
    version_label: string
    lifecycle_state: string
    processing_status?: string
    processing_error?: string | null
  } | null
  markdown_body: string | null
  sample_disclaimer: boolean
  has_file?: boolean
  original_filename?: string | null
  mime_type?: string | null
  workflow: {
    definition: string | null
    status: string
    stages: WorkflowStage[]
    evidence: Evidence[]
  } | null
}

export type MyWork = {
  drafts: { document_ref: string; title: string; version_label: string | null; lifecycle_state: string; department: string; document_type: string }[]
  in_review: { document_ref: string; title: string; version_label: string | null; lifecycle_state: string; department: string; document_type: string }[]
  ready_to_publish: { document_ref: string; title: string; version_label: string | null; lifecycle_state: string; department: string; document_type: string }[]
  inbox: { stage_id: number; stage_name: string; document_ref: string; title: string; version_label: string; department: string }[]
}

export type ClinicalUnit = {
  id: number
  code: string
  name: string
  department_id: number | null
  department_name?: string | null
  is_active?: boolean
  facility_id?: number
}

export type EventAsset = {
  id: number
  kind: string
  title: string
  notes: string | null
  unit_id: number | null
  unit_name: string | null
  original_filename: string | null
  mime_type: string | null
  has_file: boolean
  submitted_by: string | null
  submitted_at: string | null
}

export type EventAttendee = {
  id: number
  full_name: string
  unit_id: number | null
  unit_name: string | null
  designation: string | null
  present: boolean
}

export type EventListItem = {
  id: number
  title: string
  kind: string
  scheduled_on: string | null
  venue: string | null
  status: string
  chair_name: string | null
  presentation_count: number
  attendee_count: number
  unit_count: number
}

export type EventDetail = EventListItem & {
  description: string | null
  briefing_markdown: string | null
  units: ClinicalUnit[]
  assets: EventAsset[]
  attendance: EventAttendee[]
}

export type AskCitation = {
  document_id: string
  title: string
  version: string | null
  status: string | null
  effective_date: string | null
  department: string | null
  file: string | null
  paragraph: string | null
  page: number | null
  section: string | null
  source: { section: string | null; page: number | null; file: string | null; paragraph: string | null } | null
}

export type RelatedItem = {
  id: number | null
  kind: 'linked' | 'similar'
  type_code: string | null
  label: string
  note: string | null
  score: number | null
  document_ref: string
  title: string
  department: string
  document_type: string
  status: string
  version: string | null
}

export type Notice = {
  id: number
  kind: string
  title: string
  body: string | null
  document_ref: string | null
  read: boolean
  created_at: string | null
}

export type AskOut = {
  answer: string
  grounding: string
  refused: boolean
  refusal_reason: string | null
  citations: AskCitation[]
  event_id: number | null
  event_title: string | null
  export_id: string | null
  template_used: boolean
  llm_used: boolean
}

async function request<T>(path: string, options: RequestInit = {}, auth = true): Promise<T> {
  const headers = new Headers(options.headers || {})
  if (!headers.has('Content-Type') && options.body && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }
  if (auth) {
    const token = sessionStorage.getItem(ACCESS)
    if (token) headers.set('Authorization', `Bearer ${token}`)
  }
  const res = await fetch(path, { ...options, headers })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail = (data as { detail?: string }).detail
    throw new Error(typeof detail === 'string' ? detail : res.statusText)
  }
  return data as T
}

export const api = {
  token: () => sessionStorage.getItem(ACCESS),
  clear() {
    sessionStorage.removeItem(ACCESS)
    sessionStorage.removeItem(REFRESH)
  },
  async login(username: string, password: string) {
    const tokens = await request<{ access_token: string; refresh_token: string }>(
      '/api/v1/auth/login/json',
      { method: 'POST', body: JSON.stringify({ username, password }) },
      false,
    )
    sessionStorage.setItem(ACCESS, tokens.access_token)
    sessionStorage.setItem(REFRESH, tokens.refresh_token)
    return this.me()
  },
  me() {
    return request<KnowledgeUser>('/api/v1/auth/me')
  },
  health() {
    return request<{ status: string; app: string }>('/health', {}, false)
  },
  documents(params: { q?: string; type?: string; department_id?: number; status?: string } = {}) {
    const qs = new URLSearchParams()
    if (params.q) qs.set('q', params.q)
    if (params.type) qs.set('type', params.type)
    if (params.department_id) qs.set('department_id', String(params.department_id))
    if (params.status) qs.set('status', params.status)
    return request<DocumentListItem[]>(`/api/v1/documents?${qs}`)
  },
  search(body: { q?: string; filters?: Record<string, string | number | undefined>; page?: number }) {
    return request<SearchOut>('/api/v1/search', {
      method: 'POST',
      body: JSON.stringify({
        q: body.q || '',
        filters: body.filters || { status: 'effective' },
        page: body.page || 1,
        page_size: 40,
      }),
    })
  },
  async upload(ref: string, label: string, file: File) {
    const token = sessionStorage.getItem(ACCESS)
    const data = new FormData()
    data.append('file', file)
    const res = await fetch(`/api/v1/documents/${encodeURIComponent(ref)}/versions/${label}/file`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: data,
    })
    const payload = await res.json().catch(() => ({}))
    if (!res.ok) {
      const detail = (payload as { detail?: string }).detail
      throw new Error(typeof detail === 'string' ? detail : res.statusText)
    }
    return payload as DocumentDetail
  },
  async download(ref: string, label?: string) {
    const token = sessionStorage.getItem(ACCESS)
    const path = label
      ? `/api/v1/documents/${encodeURIComponent(ref)}/versions/${label}/file`
      : `/api/v1/documents/${encodeURIComponent(ref)}/file`
    const res = await fetch(path, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
    if (!res.ok) throw new Error('Download failed')
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = ref
    a.click()
    URL.revokeObjectURL(url)
  },
  document(ref: string) {
    return request<DocumentDetail>(`/api/v1/documents/${encodeURIComponent(ref)}`)
  },
  retryProcessing(ref: string, label: string) {
    return request<DocumentDetail>(
      `/api/v1/documents/${encodeURIComponent(ref)}/versions/${encodeURIComponent(label)}/processing/retry`,
      { method: 'POST', body: JSON.stringify({}) },
    )
  },
  createDocument(body: Record<string, unknown>) {
    return request<DocumentDetail>('/api/v1/documents', { method: 'POST', body: JSON.stringify(body) })
  },
  submit(ref: string, label: string, change_description: string) {
    return request<DocumentDetail>(`/api/v1/documents/${encodeURIComponent(ref)}/versions/${label}/submit`, {
      method: 'POST',
      body: JSON.stringify({ change_description }),
    })
  },
  publish(ref: string, label: string) {
    return request<DocumentDetail>(`/api/v1/documents/${encodeURIComponent(ref)}/versions/${label}/publish`, {
      method: 'POST',
      body: JSON.stringify({}),
    })
  },
  approve(stageId: number, comment?: string) {
    return request<DocumentDetail>(`/api/v1/workflow/stages/${stageId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ comment }),
    })
  },
  reject(stageId: number, comment: string) {
    return request<DocumentDetail>(`/api/v1/workflow/stages/${stageId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ comment }),
    })
  },
  myWork() {
    return request<MyWork>('/api/v1/me/work')
  },
  departments(includeInactive = false) {
    return request<{ id: number; code: string; name: string; head_user_id: number | null; approver_user_id: number | null; is_active?: boolean }[]>(
      `/api/v1/departments${includeInactive ? '?include_inactive=true' : ''}`,
    )
  },
  types() {
    return request<{ id: number; code: string; name: string }[]>('/api/v1/lookups/document-types')
  },
  classifications() {
    return request<{ id: number; code: string; name: string; level: number }[]>('/api/v1/lookups/classifications')
  },
  relationshipTypes() {
    return request<{ id: number; code: string; name: string; inverse_code: string | null }[]>(
      '/api/v1/lookups/relationship-types',
    )
  },
  related(ref: string) {
    return request<{ items: RelatedItem[] }>(`/api/v1/documents/${encodeURIComponent(ref)}/related`)
  },
  addRelated(ref: string, body: { to_ref: string; type_code: string; note?: string }) {
    return request<{ items: RelatedItem[] }>(`/api/v1/documents/${encodeURIComponent(ref)}/related`, {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },
  removeRelated(ref: string, relId: number) {
    return request<{ items: RelatedItem[] }>(
      `/api/v1/documents/${encodeURIComponent(ref)}/related/${relId}`,
      { method: 'DELETE' },
    )
  },
  notices(unread = false) {
    return request<Notice[]>(`/api/v1/notices${unread ? '?unread=true' : ''}`)
  },
  markNoticeRead(id: number) {
    return request<{ ok: boolean }>(`/api/v1/notices/${id}/read`, { method: 'POST' })
  },
  reviews() {
    return request<{
      due_in_90: number
      due_in_30: number
      due_now: number
      overdue: number
      items: { document_ref: string; title: string; department: string; due_date: string; state: string }[]
    }>('/api/v1/reviews/dashboard')
  },
  clinicalUnits() {
    return request<ClinicalUnit[]>('/api/v1/units')
  },
  adminUnits() {
    return request<ClinicalUnit[]>('/api/v1/units?include_inactive=true')
  },
  createUnit(body: { name: string; code?: string; department_id?: number | null }) {
    return request<ClinicalUnit>('/api/v1/units', { method: 'POST', body: JSON.stringify(body) })
  },
  updateUnit(id: number, body: { name?: string; code?: string; department_id?: number | null; is_active?: boolean }) {
    return request<ClinicalUnit>(`/api/v1/units/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
  },
  deleteUnit(id: number) {
    return request<void>(`/api/v1/units/${id}`, { method: 'DELETE' })
  },
  events() {
    return request<EventListItem[]>('/api/v1/events')
  },
  event(id: number | string) {
    return request<EventDetail>(`/api/v1/events/${id}`)
  },
  createEvent(body: Record<string, unknown>) {
    return request<EventDetail>('/api/v1/events', { method: 'POST', body: JSON.stringify(body) })
  },
  updateEvent(id: number, body: Record<string, unknown>) {
    return request<EventDetail>(`/api/v1/events/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
  },
  async uploadEventAsset(
    eventId: number,
    file: File | null,
    fields: { kind: string; title?: string; unit_id?: number | null; notes?: string },
  ) {
    const token = sessionStorage.getItem(ACCESS)
    const data = new FormData()
    data.append('kind', fields.kind)
    data.append('title', fields.title || '')
    if (fields.unit_id) data.append('unit_id', String(fields.unit_id))
    if (fields.notes) data.append('notes', fields.notes)
    if (file) data.append('file', file)
    const res = await fetch(`/api/v1/events/${eventId}/assets`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: data,
    })
    const payload = await res.json().catch(() => ({}))
    if (!res.ok) {
      const detail = (payload as { detail?: string }).detail
      throw new Error(typeof detail === 'string' ? detail : res.statusText)
    }
    return payload as EventDetail
  },
  addAttendance(eventId: number, rows: { full_name: string; unit_id?: number | null; designation?: string }[]) {
    return request<EventDetail>(`/api/v1/events/${eventId}/attendance`, {
      method: 'POST',
      body: JSON.stringify(rows),
    })
  },
  async downloadEventAsset(eventId: number, assetId: number, filename: string) {
    const token = sessionStorage.getItem(ACCESS)
    const res = await fetch(`/api/v1/events/${eventId}/assets/${assetId}/file`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!res.ok) throw new Error('Download failed')
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    URL.revokeObjectURL(url)
  },
  askStatus() {
    return request<{
      llm: boolean
      model: string
      semantic: boolean
      embed_model: string
      online?: boolean
      base_url?: string
      models?: string[]
      loaded?: string[]
      warm?: boolean
    }>('/api/v1/ask/status')
  },
  brain() {
    return this.askStatus()
  },
  saveBrain(body: { base_url?: string; model?: string }) {
    return request<Awaited<ReturnType<typeof api.askStatus>>>('/api/v1/ask/brain', {
      method: 'PATCH',
      body: JSON.stringify(body),
    })
  },
  preloadBrain() {
    return request<{ ok: boolean; model: string; status: string }>('/api/v1/ask/brain/preload', { method: 'POST' })
  },
  users() {
    return request<
      { id: number; username: string; email: string; full_name: string; department_id: number | null; is_active: boolean; roles: { code: string; name: string }[] }[]
    >('/api/v1/users')
  },
  roles() {
    return request<{ id: number; code: string; name: string }[]>('/api/v1/users/roles')
  },
  createUser(body: Record<string, unknown>) {
    return request('/api/v1/users', { method: 'POST', body: JSON.stringify(body) })
  },
  updateUser(id: number, body: Record<string, unknown>) {
    return request(`/api/v1/users/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
  },
  updateProfile(body: { full_name?: string; phone?: string; current_password?: string; new_password?: string }) {
    return request<KnowledgeUser>('/api/v1/auth/me', { method: 'PATCH', body: JSON.stringify(body) })
  },
  createDepartment(body: { name: string; code?: string }) {
    return request('/api/v1/departments', { method: 'POST', body: JSON.stringify(body) })
  },
  updateDepartment(id: number, body: Record<string, unknown>) {
    return request(`/api/v1/departments/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
  },
  deleteDepartment(id: number) {
    return request<void>(`/api/v1/departments/${id}`, { method: 'DELETE' })
  },
  eventKinds() {
    return request<{ id: number; code: string; name: string }[]>('/api/v1/events/kinds')
  },
  createEventKind(body: { name: string; code?: string }) {
    return request('/api/v1/events/kinds', { method: 'POST', body: JSON.stringify(body) })
  },
  updateEventKind(id: number, body: Record<string, unknown>) {
    return request(`/api/v1/events/kinds/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
  },
  deleteEventKind(id: number) {
    return request<void>(`/api/v1/events/kinds/${id}`, { method: 'DELETE' })
  },
  deleteDocument(ref: string) {
    return request<{ ok: boolean }>(`/api/v1/documents/${encodeURIComponent(ref)}`, { method: 'DELETE' })
  },
  removeFile(ref: string, label: string) {
    return request<DocumentDetail>(
      `/api/v1/documents/${encodeURIComponent(ref)}/versions/${encodeURIComponent(label)}/file`,
      { method: 'DELETE' },
    )
  },
  async ask(body: { q: string; eventId?: number | null; template?: File | null }) {
    const token = sessionStorage.getItem(ACCESS)
    const data = new FormData()
    data.append('q', body.q || '')
    if (body.eventId) data.append('event_id', String(body.eventId))
    if (body.template) data.append('template', body.template)
    const res = await fetch('/api/v1/ask', {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: data,
    })
    const payload = await res.json().catch(() => ({}))
    if (!res.ok) {
      const detail = (payload as { detail?: string }).detail
      throw new Error(typeof detail === 'string' ? detail : res.statusText)
    }
    return payload as AskOut
  },
  async downloadAskExport(exportId: string, format: 'docx' | 'pdf', filename?: string) {
    const token = sessionStorage.getItem(ACCESS)
    const res = await fetch(`/api/v1/ask/exports/${exportId}?format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!res.ok) throw new Error('Download failed')
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename || `brief.${format}`
    a.click()
    URL.revokeObjectURL(url)
  },
}
