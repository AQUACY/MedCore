<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { motion, AnimatePresence } from 'motion-v'
import IconRail from './components/IconRail.vue'
import HomeView from './components/HomeView.vue'
import ChatView from './components/ChatView.vue'
import HistoryView, { type HistoryGroup } from './components/HistoryView.vue'
import SystemsView, { type LiveSystem } from './components/SystemsView.vue'
import LoginView from './components/LoginView.vue'
import { api, type BrainStatus, type MedCoreUser } from './lib/api'
import { type ChatMessage } from './data/mock'

type View = 'home' | 'chat' | 'systems' | 'search' | 'history'
type Theme = 'light' | 'dark'

const view = ref<View>('home')
const draft = ref('')
const panelOpen = ref(true)
const messages = ref<ChatMessage[]>([])
const theme = ref<Theme>('light')
const user = ref<MedCoreUser | null>(null)
const booting = ref(true)
const chatLoading = ref(false)
const conversationId = ref<string | null>(null)
const conversationTitle = ref('Conversation')
const focusSystem = ref<string | null>(null)
const linkedConversations = ref<{ id: string; title: string }[]>([])
const parentConversationId = ref<string | null>(null)
const historyGroups = ref<HistoryGroup[]>([])
const historyLoading = ref(false)
const systems = ref<LiveSystem[]>([])
const systemsLoading = ref(false)
const systemsError = ref<string | null>(null)
const brain = ref<BrainStatus | null>(null)
const gatewayOk = ref(false)

const canManageSystems = computed(() => (user.value?.permissions || []).includes('admin.manage'))
const connectedHint = computed(() => {
  const apps = user.value?.connected_apps || {}
  const errors = user.value?.connection_errors || {}
  const parts: string[] = []
  parts.push(apps.ticketing ? 'Ticketing connected' : 'Ticketing not connected')
  if (apps.hms) parts.push('HMS connected')
  else parts.push(errors.hms ? `HMS not connected (${errors.hms})` : 'HMS not connected')
  return parts.join(' · ')
})

const activeRail = computed(() => {
  if (view.value === 'search') return 'search'
  if (view.value === 'chat') return 'history'
  return view.value
})
const isDark = computed(() => theme.value === 'dark')
const userName = computed(() => (user.value?.full_name || 'there').split(' ')[0])
const userInitials = computed(() => {
  const parts = (user.value?.full_name || 'MC').trim().split(/\s+/)
  return ((parts[0]?.[0] || '') + (parts[1]?.[0] || '')).toUpperCase() || 'MC'
})

function applyTheme(next: Theme) {
  theme.value = next
  document.documentElement.setAttribute('data-theme', next)
  localStorage.setItem('medcore-ai-theme', next)
}

function toggleTheme() {
  applyTheme(theme.value === 'dark' ? 'light' : 'dark')
}

async function bootstrap() {
  booting.value = true
  const saved = localStorage.getItem('medcore-ai-theme') as Theme | null
  if (saved === 'dark' || saved === 'light') applyTheme(saved)
  else applyTheme(window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')

  try {
    const h = await api.health()
    gatewayOk.value = !!h.ok
  } catch {
    gatewayOk.value = false
  }

  if (api.getToken()) {
    try {
      user.value = await api.me()
      await loadSystems()
      await loadHistory()
    } catch {
      api.clearSession()
      user.value = null
    }
  }
  booting.value = false
}

async function loadSystems() {
  systemsLoading.value = true
  systemsError.value = null
  try {
    systems.value = await api.systems()
    try {
      brain.value = await api.brain()
    } catch {
      brain.value = null
    }
  } catch (e: any) {
    systemsError.value = e?.message || 'Could not load connected systems'
  } finally {
    systemsLoading.value = false
  }
}

onMounted(bootstrap)

watch(theme, (next) => {
  document.documentElement.setAttribute('data-theme', next)
})

async function loadHistory() {
  historyLoading.value = true
  try {
    historyGroups.value = await api.conversations()
  } catch {
    historyGroups.value = []
  } finally {
    historyLoading.value = false
  }
}

function navigate(next: View) {
  if (next === 'search') {
    view.value = 'home'
    draft.value = ''
    return
  }
  view.value = next
  if (next === 'systems') loadSystems()
  if (next === 'history') loadHistory()
}

async function onLoginSuccess() {
  user.value = api.getCachedUser() || (await api.me())
  await loadSystems()
  await loadHistory()
  view.value = 'home'
}

function logout() {
  api.logout()
  user.value = null
  messages.value = []
  systems.value = []
  historyGroups.value = []
  conversationId.value = null
  conversationTitle.value = 'Conversation'
}

function startNewConversation() {
  conversationId.value = null
  conversationTitle.value = 'Conversation'
  messages.value = []
  draft.value = ''
  linkedConversations.value = []
  parentConversationId.value = null
  view.value = 'chat'
}

function openSystem(id: string) {
  const sys = systems.value.find((s) => s.system_id === id)
  if (sys?.connector_ready) {
    focusSystem.value = id
    conversationId.value = null
    conversationTitle.value = sys.name
    messages.value = []
    draft.value = ''
    view.value = 'chat'
    return
  }
  navigate('systems')
}

async function pushAssistantFromResponse(data: Awaited<ReturnType<typeof api.chat>>) {
  if (data.linked_conversations?.length) linkedConversations.value = data.linked_conversations
  if (data.parent_conversation_id) parentConversationId.value = data.parent_conversation_id
  if (data.open_conversation_id) {
    await openConversation(data.open_conversation_id)
    return
  }
  if (data.conversation_id) conversationId.value = data.conversation_id
  if (!data.ok) {
    messages.value.push({
      id: String(Date.now() + 1),
      role: 'assistant',
      content: data.error || 'MedCore AI could not complete that request.'
    })
    return
  }
  messages.value.push({
    id: String(Date.now() + 1),
    role: 'assistant',
    content: data.content || '',
    meta: data.source_system
      ? `Source · ${data.source_system}${data.tool_used ? ` · ${data.tool_used}` : ''}`
      : undefined,
    actions: data.actions || [],
    requiresConfirmation: !!data.requires_confirmation,
    pendingActionId: data.pending_action?.action_id,
    pendingKind: data.pending_action?.kind,
    pendingLabel: data.pending_action?.label
  })
  loadHistory()
}

const chatAbort = ref<AbortController | null>(null)

function stopChat() {
  chatAbort.value?.abort()
  chatAbort.value = null
  chatLoading.value = false
  const last = messages.value[messages.value.length - 1]
  if (last?.working) last.working = false
  if (!messages.value.some((m) => m.content === 'Stopped.' && m.role === 'assistant')) {
    messages.value.push({
      id: String(Date.now() + 1),
      role: 'assistant',
      content: 'Stopped.'
    })
  }
}

function beginRequest() {
  chatAbort.value?.abort()
  chatAbort.value = new AbortController()
  chatLoading.value = true
}

function isAbort(e: unknown) {
  return e instanceof DOMException && e.name === 'AbortError'
}

async function startChat(prompt?: string) {
  if (chatLoading.value) return
  const text = (typeof prompt === 'string' ? prompt : draft.value).trim()
  if (!text) {
    view.value = 'chat'
    return
  }
  const fromHome = view.value === 'home'
  if (fromHome) {
    conversationId.value = null
    conversationTitle.value = text.length > 52 ? `${text.slice(0, 49)}…` : text
    messages.value = []
  }
  view.value = 'chat'
  messages.value.push({ id: String(Date.now()), role: 'user', content: text })
  draft.value = ''
  beginRequest()
  try {
    const data = await api.chat(text, conversationId.value, {
      signal: chatAbort.value?.signal,
      focusSystem: focusSystem.value
    })
    await pushAssistantFromResponse(data)
  } catch (e: any) {
    if (isAbort(e)) return
    messages.value.push({
      id: String(Date.now() + 1),
      role: 'assistant',
      content: e?.message || 'MedCore AI is unavailable. The Ticketing system may still be reachable separately.'
    })
  } finally {
    if (chatAbort.value) chatLoading.value = false
  }
}

async function openConversation(id: string) {
  view.value = 'chat'
  chatLoading.value = true
  try {
    const data = await api.conversation(id)
    conversationId.value = data.id
    conversationTitle.value = data.title || 'Conversation'
    parentConversationId.value = data.parent_conversation_id || null
    linkedConversations.value = data.linked_conversations || []
    messages.value = (data.messages || []).map((m) => ({
      id: m.id,
      role: m.role,
      content: m.content,
      meta: m.meta || undefined,
      actions: m.actions || [],
      requiresConfirmation: !!m.requires_confirmation,
      pendingActionId: m.pending_action_id || undefined,
      pendingKind: m.pending_kind || undefined,
      pendingLabel: m.pending_label || undefined
    }))
  } catch (e: any) {
    messages.value = [
      {
        id: String(Date.now()),
        role: 'assistant',
        content: e?.message || 'Could not open that conversation.'
      }
    ]
  } finally {
    chatLoading.value = false
  }
}

async function deleteConversation(id: string) {
  try {
    await api.deleteConversation(id)
    if (conversationId.value === id) startNewConversation()
    await loadHistory()
  } catch {
    /* keep current list */
  }
}

async function confirmAction(actionId: string) {
  if (chatLoading.value) return
  view.value = 'chat'
  const target = messages.value.find((m) => m.pendingActionId === actionId)
  if (target) target.working = true
  beginRequest()
  try {
    const data = await api.chat('Approve', conversationId.value, {
      confirmActionId: actionId,
      signal: chatAbort.value?.signal,
      focusSystem: focusSystem.value
    })
    if (target) {
      target.working = false
      target.requiresConfirmation = false
    }
    await pushAssistantFromResponse(data)
  } catch (e: any) {
    if (target) target.working = false
    if (isAbort(e)) return
    messages.value.push({
      id: String(Date.now() + 1),
      role: 'assistant',
      content: e?.message || 'Could not confirm that action.'
    })
  } finally {
    if (chatAbort.value) chatLoading.value = false
  }
}

async function cancelAction(actionId: string) {
  if (chatLoading.value) return
  view.value = 'chat'
  beginRequest()
  try {
    const data = await api.chat('Cancel', conversationId.value, {
      cancelActionId: actionId,
      signal: chatAbort.value?.signal,
      focusSystem: focusSystem.value
    })
    const target = messages.value.find((m) => m.pendingActionId === actionId)
    if (target) target.requiresConfirmation = false
    await pushAssistantFromResponse(data)
  } catch (e: any) {
    if (isAbort(e)) return
    messages.value.push({
      id: String(Date.now() + 1),
      role: 'assistant',
      content: e?.message || 'Could not cancel that action.'
    })
  } finally {
    if (chatAbort.value) chatLoading.value = false
  }
}

function onPrompt(value: string) {
  if (chatLoading.value) return
  if (value === 'Show systems' || value === 'What connected systems are online?') {
    view.value = 'systems'
    loadSystems()
    return
  }
  if (value === 'Approve' || (value.startsWith('Open ') && value.endsWith('in a new chat'))) {
    const pending = [...messages.value].reverse().find((m) => m.pendingActionId)
    if (pending?.pendingActionId) {
      confirmAction(pending.pendingActionId)
      return
    }
  }
  if (value === 'Cancel') {
    const pending = [...messages.value].reverse().find((m) => m.pendingActionId)
    if (pending?.pendingActionId) {
      cancelAction(pending.pendingActionId)
      return
    }
  }
  startChat(value)
}
</script>

<template>
  <div class="app">
    <div class="mc-atmosphere" aria-hidden="true" />

    <div class="shell">
      <IconRail
        v-if="user"
        :active="activeRail"
        :dark="isDark"
        :initials="userInitials"
        @navigate="navigate"
        @toggle-theme="toggleTheme"
      />

      <main class="stage glass">
        <div v-if="booting" class="boot">Starting MedCore AI…</div>

        <LoginView v-else-if="!user" @success="onLoginSuccess" />

        <AnimatePresence v-else mode="wait">
          <motion.div
            :key="view"
            class="stage__inner"
            :initial="{ opacity: 0, y: 10 }"
            :animate="{ opacity: 1, y: 0 }"
            :exit="{ opacity: 0, y: -8 }"
            :transition="{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }"
          >
            <HomeView
              v-if="view === 'home'"
              :draft="draft"
              :user-name="userName"
              :is-dark="isDark"
              :systems="systems"
              @update:draft="draft = $event"
              @submit="startChat"
              @prompt="onPrompt"
              @open-system="openSystem"
              @toggle-theme="toggleTheme"
            />
            <ChatView
              v-else-if="view === 'chat'"
              :messages="messages"
              :draft="draft"
              :panel-open="panelOpen"
              :is-dark="isDark"
              :loading="chatLoading"
              :title="conversationTitle"
              :history-groups="historyGroups"
              :active-conversation-id="conversationId"
              :systems="systems"
              :focus-system="focusSystem"
              :linked-conversations="linkedConversations"
              :parent-conversation-id="parentConversationId"
              @update:draft="draft = $event"
              @update:focus-system="focusSystem = $event"
              @submit="startChat"
              @toggle-panel="panelOpen = !panelOpen"
              @prompt="onPrompt"
              @toggle-theme="toggleTheme"
              @confirm="confirmAction"
              @cancel="cancelAction"
              @open-history="openConversation"
              @new-conversation="startNewConversation"
              @stop="stopChat"
            />
            <HistoryView
              v-else-if="view === 'history'"
              :groups="historyGroups"
              :active-id="conversationId"
              :loading="historyLoading"
              :is-dark="isDark"
              @open="openConversation"
              @new="startNewConversation"
              @delete="deleteConversation"
              @toggle-theme="toggleTheme"
            />
            <SystemsView
              v-else
              :is-dark="isDark"
              :systems="systems"
              :brain="brain"
              :loading="systemsLoading"
              :error="systemsError"
              :can-manage="canManageSystems"
              @toggle-theme="toggleTheme"
              @refresh="loadSystems"
            />
          </motion.div>
        </AnimatePresence>

        <div v-if="user" class="session-bar">
          <span>{{ user.full_name }} · {{ gatewayOk ? 'Gateway online' : 'Gateway unreachable' }} · {{ connectedHint }}</span>
          <button type="button" @click="logout">Sign out</button>
        </div>
      </main>
    </div>
  </div>
</template>

<style scoped>
.app {
  position: relative;
  height: 100%;
  min-height: 100vh;
  padding: 18px;
}

.shell {
  position: relative;
  z-index: 1;
  height: calc(100vh - 36px);
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr);
  gap: 14px;
}

.shell:not(:has(.rail)) {
  grid-template-columns: 1fr;
}

.stage {
  border-radius: 32px;
  padding: 18px;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.stage__inner {
  flex: 1;
  min-height: 0;
}

.boot {
  height: 100%;
  display: grid;
  place-items: center;
  color: var(--muted);
}

.session-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
  font-size: 0.78rem;
  color: var(--muted);
}

.session-bar button {
  color: var(--teal);
  font-weight: 600;
}

@media (max-width: 720px) {
  .app {
    padding: 10px;
  }

  .shell {
    height: calc(100vh - 20px);
    grid-template-columns: 1fr;
    grid-template-rows: minmax(0, 1fr) auto;
  }

  .shell :deep(.rail) {
    order: 2;
  }

  .stage {
    order: 1;
    border-radius: 24px;
    padding: 12px;
  }
}
</style>
