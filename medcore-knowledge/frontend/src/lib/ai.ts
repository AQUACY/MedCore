const ACCESS = 'medcore_knowledge_ai_access'
const REFRESH = 'medcore_knowledge_ai_refresh'

export type AiChatOut = {
  ok: boolean
  content?: string | null
  error?: string | null
  source_system?: string | null
  tool_used?: string | null
  actions?: string[]
  conversation_id?: string | null
  requires_confirmation?: boolean
  pending_action?: { action_id: string; tool: string; summary: string; kind?: string; label?: string } | null
}

export type AiSystem = {
  system_id: string
  short: string
  status: string
  connector_ready?: boolean
}

async function request<T>(path: string, options: RequestInit = {}, auth = true): Promise<T> {
  const headers = new Headers(options.headers || {})
  if (!headers.has('Content-Type') && options.body) headers.set('Content-Type', 'application/json')
  if (auth) {
    const token = sessionStorage.getItem(ACCESS)
    if (token) headers.set('Authorization', `Bearer ${token}`)
  }
  const res = await fetch(`/ai-api${path}`, { ...options, headers })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail = (data as { detail?: string }).detail
    throw new Error(typeof detail === 'string' ? detail : res.statusText || 'MedCore AI is unreachable')
  }
  return data as T
}

export const ai = {
  token: () => sessionStorage.getItem(ACCESS),
  connected: () => Boolean(sessionStorage.getItem(ACCESS)),
  clear() {
    sessionStorage.removeItem(ACCESS)
    sessionStorage.removeItem(REFRESH)
  },
  async login(username: string, password: string) {
    const tokens = await request<{ access_token: string; refresh_token: string }>(
      '/api/v1/auth/login',
      { method: 'POST', body: JSON.stringify({ username, password }) },
      false,
    )
    sessionStorage.setItem(ACCESS, tokens.access_token)
    sessionStorage.setItem(REFRESH, tokens.refresh_token)
    return request<{ connected_apps?: Record<string, boolean> }>('/api/v1/auth/me')
  },
  async logout() {
    try {
      if (sessionStorage.getItem(ACCESS)) await request('/api/v1/auth/logout', { method: 'POST' })
    } catch {
      /* session is dropped locally either way */
    }
    this.clear()
  },
  async ping() {
    try {
      await request('/health', {}, false)
      return true
    } catch {
      return false
    }
  },
  systems() {
    return request<AiSystem[]>('/api/v1/registry/systems')
  },
  chat(
    message: string,
    conversationId?: string | null,
    opts?: { confirmActionId?: string; cancelActionId?: string; focusSystem?: string | null },
  ) {
    return request<AiChatOut>('/api/v1/chat', {
      method: 'POST',
      body: JSON.stringify({
        message,
        conversation_id: conversationId || null,
        confirm_action_id: opts?.confirmActionId || null,
        cancel_action_id: opts?.cancelActionId || null,
        focus_system: opts?.focusSystem || null,
      }),
    })
  },
}
