import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { ai } from '../lib/ai'
import { api, type KnowledgeUser } from '../lib/api'

export const useAuth = defineStore('auth', () => {
  const user = ref<KnowledgeUser | null>(null)
  const booting = ref(true)
  const aiConnected = ref(false)
  const aiApps = ref<Record<string, boolean>>({})

  const initials = computed(() => {
    const parts = (user.value?.full_name || 'K').trim().split(/\s+/)
    return ((parts[0]?.[0] || '') + (parts[1]?.[0] || '')).toUpperCase() || 'K'
  })
  const firstName = computed(() => (user.value?.full_name || 'there').split(' ')[0])
  const canAuthor = computed(() => has('document.create'))
  const canGovern = computed(() => has('document.approve') || has('review.manage') || has('org.manage'))
  const canManageOrg = computed(() => has('org.manage'))
  const canAsk = computed(() => has('ai.ask'))
  const canRelate = computed(() => has('document.relate'))
  const canManageUsers = computed(() => has('user.manage'))

  function has(code: string) {
    const u = user.value
    if (!u) return false
    if (u.roles.some((r) => r.code === 'system_admin' || r.code === 'knowledge_admin')) return true
    return u.permissions.includes(code)
  }

  async function bootstrap() {
    booting.value = true
    if (!api.token()) {
      user.value = null
      booting.value = false
      return
    }
    try {
      user.value = await api.me()
      aiConnected.value = ai.connected()
    } catch {
      api.clear()
      user.value = null
      ai.clear()
      aiConnected.value = false
    }
    booting.value = false
  }

  async function login(username: string, password: string) {
    user.value = await api.login(username, password)
    try {
      const me = await ai.login(username, password)
      aiConnected.value = true
      aiApps.value = me.connected_apps || {}
    } catch {
      ai.clear()
      aiConnected.value = false
      aiApps.value = {}
    }
  }

  async function logout() {
    await ai.logout()
    api.clear()
    user.value = null
    aiConnected.value = false
    aiApps.value = {}
  }

  return {
    user,
    booting,
    aiConnected,
    aiApps,
    initials,
    firstName,
    canAuthor,
    canGovern,
    canManageOrg,
    canManageUsers,
    canAsk,
    canRelate,
    has,
    bootstrap,
    login,
    logout,
  }
})
