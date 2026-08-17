import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import api from '@/boot/axios'

export interface Role {
  id: number
  code: string
  name: string
}

export interface UserMe {
  id: number
  email: string
  username: string
  full_name: string
  phone?: string | null
  department_id?: number | null
  is_active: boolean
  auth_provider: string
  roles: Role[]
  permissions: string[]
}

export const useAuthStore = defineStore('auth', () => {
  const user = ref<UserMe | null>(null)
  const accessToken = ref<string | null>(null)
  const refreshToken = ref<string | null>(null)

  const isAuthenticated = computed(() => !!accessToken.value && !!user.value)
  const permissions = computed(() => new Set(user.value?.permissions || []))
  const roleCodes = computed(() => new Set((user.value?.roles || []).map((r) => r.code)))

  function hasPermission(...codes: string[]) {
    return codes.some((c) => permissions.value.has(c))
  }

  function hydrate() {
    accessToken.value = localStorage.getItem('mc_access_token')
    refreshToken.value = localStorage.getItem('mc_refresh_token')
  }

  async function login(username: string, password: string) {
    const { data } = await api.post('/api/v1/auth/login/json', { username, password })
    accessToken.value = data.access_token
    refreshToken.value = data.refresh_token
    localStorage.setItem('mc_access_token', data.access_token)
    localStorage.setItem('mc_refresh_token', data.refresh_token)
    await fetchMe()
  }

  async function fetchMe() {
    const { data } = await api.get<UserMe>('/api/v1/auth/me')
    user.value = data
  }

  function logout() {
    user.value = null
    accessToken.value = null
    refreshToken.value = null
    localStorage.removeItem('mc_access_token')
    localStorage.removeItem('mc_refresh_token')
  }

  return {
    user,
    accessToken,
    refreshToken,
    isAuthenticated,
    permissions,
    roleCodes,
    hasPermission,
    hydrate,
    login,
    fetchMe,
    logout
  }
})
