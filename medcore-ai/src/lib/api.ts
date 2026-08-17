export type LiveSystem = {
  system_id: string
  name: string
  short: string
  status: string
  description?: string
  accent: string
  capabilities: string[]
  base_url?: string | null
  placeholder?: string | null
  hint?: string | null
  connector_ready?: boolean
}

export type BrainStatus = {
  base_url: string
  model: string
  status: string
  models: string[]
  loaded: { name?: string | null; processor: string; size_vram: number }[]
  processor: string
  gpu_hint: string
  reboot_steps: string[]
}

const TOKEN_KEY = 'medcore_ai_access_token'
const REFRESH_KEY = 'medcore_ai_refresh_token'
const USER_KEY = 'medcore_ai_user'

export type MedCoreUser = {
  id: number
  email: string
  username: string
  full_name: string
  staff_id?: string | null
  permissions: string[]
  roles: { code: string; name: string }[]
  connected_apps?: Record<string, boolean>
  connection_errors?: Record<string, string>
}

async function request<T>(path: string, options: RequestInit = {}, auth = true): Promise<T> {
  const headers = new Headers(options.headers || {})
  if (!headers.has('Content-Type') && options.body && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }
  if (auth) {
    const token = localStorage.getItem(TOKEN_KEY)
    if (token) headers.set('Authorization', `Bearer ${token}`)
  }
  const res = await fetch(path, { ...options, headers })
  if (options.signal?.aborted) {
    throw new DOMException('Aborted', 'AbortError')
  }
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail = data?.detail
    throw new Error(typeof detail === 'string' ? detail : detail ? JSON.stringify(detail) : res.statusText)
  }
  return data as T
}

export const api = {
  getToken: () => localStorage.getItem(TOKEN_KEY),
  clearSession() {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(REFRESH_KEY)
    localStorage.removeItem(USER_KEY)
  },
  saveSession(access: string, refresh: string, user?: MedCoreUser) {
    localStorage.setItem(TOKEN_KEY, access)
    localStorage.setItem(REFRESH_KEY, refresh)
    if (user) localStorage.setItem(USER_KEY, JSON.stringify(user))
  },
  getCachedUser(): MedCoreUser | null {
    const raw = localStorage.getItem(USER_KEY)
    if (!raw) return null
    try {
      return JSON.parse(raw) as MedCoreUser
    } catch {
      return null
    }
  },
  async login(username: string, password: string) {
    const tokens = await request<{ access_token: string; refresh_token: string }>(
      '/api/v1/auth/login',
      { method: 'POST', body: JSON.stringify({ username, password }) },
      false
    )
    this.saveSession(tokens.access_token, tokens.refresh_token)
    const user = await this.me()
    this.saveSession(tokens.access_token, tokens.refresh_token, user)
    return user
  },
  me() {
    return request<MedCoreUser>('/api/v1/auth/me')
  },
  async logout() {
    try {
      await request('/api/v1/auth/logout', { method: 'POST' })
    } catch {
      // session is cleared locally regardless
    }
    this.clearSession()
  },
  health() {
    return request<{ ok: boolean; service?: string }>('/health', {}, false)
  },
  systems() {
    return request<LiveSystem[]>('/api/v1/registry/systems')
  },
  saveSystem(systemId: string, baseUrl: string) {
    return request<LiveSystem>(`/api/v1/registry/systems/${systemId}`, {
      method: 'PATCH',
      body: JSON.stringify({ base_url: baseUrl })
    })
  },
  probeSystem(systemId: string) {
    return request<LiveSystem>(`/api/v1/registry/systems/${systemId}/probe`, {
      method: 'POST'
    })
  },
  brain() {
    return request<BrainStatus>('/api/v1/registry/brain')
  },
  saveBrain(payload: { base_url?: string; model?: string }) {
    return request<BrainStatus>('/api/v1/registry/brain', {
      method: 'PATCH',
      body: JSON.stringify(payload)
    })
  },
  preloadBrain() {
    return request<{ ok: boolean; processor?: string; status?: string; model?: string }>(
      '/api/v1/registry/brain/preload',
      { method: 'POST' }
    )
  },
  chat(
    message: string,
    conversationId?: string | null,
    opts?: {
      confirmActionId?: string
      cancelActionId?: string
      focusSystem?: string | null
      signal?: AbortSignal
    }
  ) {
    return request<{
      ok: boolean
      content?: string
      error?: string
      source_system?: string
      tool_used?: string
      actions?: string[]
      conversation_id?: string
      requires_confirmation?: boolean
      pending_action?: { action_id: string; tool: string; summary: string; kind?: string; label?: string }
      open_conversation_id?: string | null
      linked_conversations?: { id: string; title: string }[]
      parent_conversation_id?: string | null
    }>('/api/v1/chat', {
      method: 'POST',
      body: JSON.stringify({
        message,
        conversation_id: conversationId || null,
        confirm_action_id: opts?.confirmActionId || null,
        cancel_action_id: opts?.cancelActionId || null,
        focus_system: opts?.focusSystem || null
      }),
      signal: opts?.signal
    })
  },
  conversations() {
    return request<{ label: string; items: { id: string; title: string; updated_at?: string | null }[] }[]>(
      '/api/v1/conversations'
    )
  },
  conversation(id: string) {
    return request<{
      id: string
      title: string
      parent_conversation_id?: string | null
      linked_conversations?: { id: string; title: string }[]
      workspace_kind?: string | null
      messages: {
        id: string
        role: 'user' | 'assistant'
        content: string
        meta?: string | null
        actions?: string[]
        requires_confirmation?: boolean
        pending_action_id?: string | null
        pending_kind?: string | null
        pending_label?: string | null
      }[]
    }>(`/api/v1/conversations/${id}`)
  },
  deleteConversation(id: string) {
    return request<{ ok: boolean }>(`/api/v1/conversations/${id}`, { method: 'DELETE' })
  },
}
