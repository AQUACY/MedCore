<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { motion } from 'motion-v'
import Composer from './Composer.vue'
import { systems as fallbackSystems, type ChatMessage } from '../data/mock'
import type { HistoryGroup } from './HistoryView.vue'

const props = defineProps<{
  messages: ChatMessage[]
  draft: string
  panelOpen: boolean
  isDark?: boolean
  loading?: boolean
  title?: string
  historyGroups?: HistoryGroup[]
  activeConversationId?: string | null
  systems?: { system_id: string; short: string; status: string; capabilities: string[]; connector_ready?: boolean }[]
  focusSystem?: string | null
  linkedConversations?: { id: string; title: string }[]
  parentConversationId?: string | null
}>()

const emit = defineEmits<{
  (e: 'update:draft', value: string): void
  (e: 'update:focusSystem', value: string | null): void
  (e: 'submit', text?: string): void
  (e: 'toggle-panel'): void
  (e: 'prompt', value: string): void
  (e: 'toggle-theme'): void
  (e: 'confirm', actionId: string): void
  (e: 'cancel', actionId: string): void
  (e: 'open-history', id: string): void
  (e: 'new-conversation'): void
  (e: 'stop'): void
}>()

const scroller = ref<HTMLElement | null>(null)

watch(
  () => props.messages.length,
  async () => {
    await nextTick()
    if (scroller.value) scroller.value.scrollTop = scroller.value.scrollHeight
  }
)

const onlineCount = computed(() => displaySystems.value.filter((s) => s.status === 'online').length)
const readySystems = computed(() =>
  displaySystems.value.filter((s) => s.connector_ready && ['ticketing', 'hms', 'knowledge'].includes(s.id))
)
const focusLabel = computed(() => {
  if (!props.focusSystem) return 'All systems'
  const match = displaySystems.value.find((s) => s.id === props.focusSystem)
  return match?.short || props.focusSystem
})
const displaySystems = computed(() => {
  if (props.systems?.length) {
    return props.systems.map((s) => ({
      id: s.system_id,
      short: s.short,
      status: s.status,
      capabilities: s.capabilities || [],
      connector_ready: !!s.connector_ready,
    }))
  }
  return fallbackSystems.map((s) => ({
    id: s.id,
    short: s.short,
    status: s.status,
    capabilities: s.capabilities || [],
    connector_ready: s.id === 'ticketing' || s.id === 'hms',
  }))
})
</script>

<template>
  <section class="chat">
    <div class="chat__main glass-strong">
      <header class="chat__header">
        <div>
          <div class="chat__title">{{ title || 'Conversation' }}</div>
          <div class="chat__subtitle">Asking · {{ focusLabel }}</div>
          <div class="chat__focus">
            <button
              type="button"
              class="chat__focus-btn"
              :class="{ 'is-active': !focusSystem }"
              @click="emit('update:focusSystem', null)"
            >
              All
            </button>
            <button
              v-for="sys in readySystems"
              :key="sys.id"
              type="button"
              class="chat__focus-btn"
              :class="{ 'is-active': focusSystem === sys.id }"
              @click="emit('update:focusSystem', sys.id)"
            >
              {{ sys.short }}
            </button>
          </div>
          <div v-if="parentConversationId || linkedConversations?.length" class="chat__links">
            <button
              v-if="parentConversationId"
              type="button"
              class="chat__link"
              @click="emit('open-history', parentConversationId)"
            >
              Back to main chat
            </button>
            <button
              v-for="link in linkedConversations"
              :key="link.id"
              type="button"
              class="chat__link"
              :class="{ 'is-active': link.id === activeConversationId }"
              @click="emit('open-history', link.id)"
            >
              {{ link.title }}
            </button>
          </div>
        </div>
        <div class="chat__header-actions">
          <button class="theme-toggle glass" type="button" @click="emit('toggle-theme')">
            <span class="theme-toggle__icon">{{ isDark ? '☀' : '☾' }}</span>
            {{ isDark ? 'Light' : 'Dark' }}
          </button>
          <button class="chat__panel-btn glass" type="button" @click="emit('toggle-panel')">
            {{ panelOpen ? 'Hide panel' : 'Systems & history' }}
          </button>
        </div>
      </header>

      <div ref="scroller" class="chat__stream">
        <div v-if="!messages.length && !loading" class="chat__empty">
          Continue this conversation, or start a new one from History.
        </div>
        <motion.div
          v-for="(m, i) in messages"
          :key="m.id"
          class="bubble"
          :class="`is-${m.role}`"
          :initial="{ opacity: 0, y: 12 }"
          :animate="{ opacity: 1, y: 0 }"
          :transition="{ delay: Math.min(i * 0.04, 0.2), type: 'spring', stiffness: 280, damping: 24 }"
        >
          <div class="bubble__text">{{ m.content }}</div>
          <div v-if="m.meta" class="bubble__meta">{{ m.meta }}</div>
          <div v-if="m.working" class="bubble__working">Working…</div>
          <div v-else-if="m.requiresConfirmation && m.pendingActionId && m.pendingKind === 'workspace'" class="bubble__confirm">
            <button
              type="button"
              class="bubble__approve"
              :disabled="loading"
              @click="emit('confirm', m.pendingActionId!)"
            >
              {{ loading ? 'Working…' : m.pendingLabel || 'Open claims in a new chat' }}
            </button>
            <button
              type="button"
              class="bubble__cancel"
              :disabled="loading"
              @click="emit('cancel', m.pendingActionId!)"
            >
              Not now
            </button>
          </div>
          <div v-else-if="m.requiresConfirmation && m.pendingActionId" class="bubble__confirm">
            <button
              type="button"
              class="bubble__approve"
              :disabled="loading"
              @click="emit('confirm', m.pendingActionId!)"
            >
              {{ loading ? 'Working…' : 'Approve' }}
            </button>
            <button
              type="button"
              class="bubble__cancel"
              :disabled="loading"
              @click="emit('cancel', m.pendingActionId!)"
            >
              Cancel
            </button>
          </div>
          <div v-else-if="m.actions?.length" class="bubble__actions">
            <button
              v-for="action in m.actions"
              :key="action"
              type="button"
              class="bubble__action"
              :disabled="loading"
              @click="emit('prompt', action)"
            >
              {{ action }}
            </button>
          </div>
        </motion.div>
        <div v-if="loading" class="bubble is-assistant chat__pending">Working on that…</div>
      </div>

      <div class="chat__composer">
        <Composer
          :model-value="draft"
          :busy="loading"
          placeholder="Ask a follow-up…"
          @update:model-value="emit('update:draft', $event)"
          @submit="(text: string) => emit('submit', text)"
          @stop="emit('stop')"
        />
      </div>
    </div>

    <aside v-if="panelOpen" class="chat__side glass">
      <div class="side__head">
        <div>
          <div class="side__label">Connected systems</div>
          <div class="side__value">{{ onlineCount }} online · {{ displaySystems.length }} registered</div>
        </div>
        <button class="side__share" type="button">Share</button>
      </div>

      <div class="side__systems">
        <div v-for="sys in displaySystems" :key="sys.id" class="side__sys">
          <div class="side__sys-top">
            <span class="side__dot" :data-status="sys.status" />
            <strong>{{ sys.short }}</strong>
            <button
              v-if="sys.connector_ready"
              type="button"
              class="side__focus"
              :class="{ 'is-active': focusSystem === sys.id }"
              @click="emit('update:focusSystem', focusSystem === sys.id ? null : sys.id)"
            >
              {{ focusSystem === sys.id ? 'Focused' : 'Focus' }}
            </button>
          </div>
          <ul>
            <li v-for="cap in sys.capabilities.slice(0, 4)" :key="cap">{{ cap }}</li>
          </ul>
        </div>
      </div>

      <div class="side__history">
        <div class="side__history-head">
          <div class="side__label">History</div>
          <button class="side__new" type="button" @click="emit('new-conversation')">New</button>
        </div>
        <div v-if="!historyGroups?.length" class="side__empty">No saved conversations yet.</div>
        <div v-for="group in historyGroups" :key="group.label" class="side__group">
          <div class="side__group-label">{{ group.label }}</div>
          <button
            v-for="item in group.items"
            :key="item.id"
            type="button"
            class="side__item"
            :class="{ 'is-active': item.id === activeConversationId }"
            @click="emit('open-history', item.id)"
          >
            {{ item.title }}
          </button>
        </div>
      </div>
    </aside>
  </section>
</template>

<style scoped>
.chat {
  height: 100%;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 300px;
  gap: 14px;
  min-height: 0;
}

.chat:not(:has(.chat__side)) {
  grid-template-columns: 1fr;
}

.chat__main {
  border-radius: var(--radius-xl);
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.chat__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 18px 20px;
  border-bottom: 1px solid var(--line);
}

.chat__header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.chat__title {
  font-family: var(--font-display);
  font-weight: 650;
  letter-spacing: -0.02em;
}

.chat__subtitle {
  margin-top: 2px;
  font-size: 0.8rem;
  color: var(--muted);
}

.chat__focus {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
}

.chat__focus-btn {
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 0.72rem;
  font-weight: 600;
  color: var(--muted);
  background: var(--surface-soft);
  border: 1px solid var(--line);
}

.chat__focus-btn.is-active {
  color: var(--teal);
  border-color: rgba(15, 118, 110, 0.35);
  background: rgba(15, 118, 110, 0.1);
}

.chat__links {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.chat__link {
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 0.72rem;
  font-weight: 600;
  color: var(--teal);
  background: rgba(15, 118, 110, 0.08);
  border: 1px solid rgba(15, 118, 110, 0.28);
  max-width: 280px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat__link.is-active {
  background: rgba(15, 118, 110, 0.16);
}

.chat__panel-btn {
  border-radius: 999px;
  padding: 8px 12px;
  font-size: 0.8rem;
  font-weight: 500;
}

.chat__stream {
  flex: 1;
  overflow: auto;
  padding: 22px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.bubble {
  max-width: min(560px, 92%);
  padding: 14px 16px;
  border-radius: 18px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
  line-height: 1.5;
  font-size: 0.95rem;
}

.bubble.is-user {
  align-self: flex-end;
  background: linear-gradient(160deg, #122826, #071412);
  color: #ecfffb;
  border-bottom-right-radius: 8px;
}

.bubble.is-assistant {
  align-self: flex-start;
  background: var(--bubble-assistant);
  border: 1px solid var(--line);
  border-bottom-left-radius: 8px;
  color: var(--text);
}

.bubble__meta {
  margin-top: 10px;
  font-size: 0.75rem;
  color: var(--muted);
}

.bubble.is-user .bubble__meta {
  color: rgba(236, 255, 251, 0.65);
}

.bubble__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}

.bubble__action {
  padding: 7px 11px;
  border-radius: 999px;
  background: var(--bubble-action-bg);
  color: var(--bubble-action-fg);
  font-size: 0.78rem;
  font-weight: 550;
}

.bubble__confirm {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

.bubble__approve,
.bubble__cancel {
  padding: 8px 14px;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 600;
}

.bubble__working {
  margin-top: 10px;
  font-size: 0.78rem;
  font-weight: 650;
  color: var(--teal);
}

.bubble__approve {
  background: #0f766e;
  color: #ecfffb;
}

.bubble__approve:disabled,
.bubble__cancel:disabled,
.bubble__action:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.bubble__cancel {
  background: transparent;
  border: 1px solid var(--line);
  color: var(--muted);
}

.chat__composer {
  padding: 14px 16px 16px;
  border-top: 1px solid var(--line);
}

.chat__side {
  border-radius: var(--radius-xl);
  padding: 18px 16px;
  overflow: auto;
  min-height: 0;
}

.side__head {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  align-items: flex-start;
  margin-bottom: 16px;
}

.side__label {
  font-size: 0.75rem;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--muted);
  font-weight: 600;
}

.side__value {
  margin-top: 4px;
  font-weight: 600;
  font-size: 0.92rem;
}

.side__share {
  padding: 8px 12px;
  border-radius: 999px;
  background: var(--cta-bg);
  color: var(--cta-fg);
  font-size: 0.78rem;
  font-weight: 550;
}

.side__systems {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 22px;
}

.side__sys {
  padding: 12px;
  border-radius: 16px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
}

.side__sys-top {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.side__focus {
  margin-left: auto;
  font-size: 0.68rem;
  font-weight: 650;
  color: var(--muted);
}

.side__focus.is-active {
  color: var(--teal);
}

.side__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--status-idle);
}

.side__dot[data-status='online'] {
  background: var(--teal-bright);
  box-shadow: 0 0 0 4px rgba(20, 184, 166, 0.16);
}

.side__sys ul {
  margin: 0;
  padding-left: 16px;
  color: var(--muted);
  font-size: 0.8rem;
  line-height: 1.55;
}

.side__history {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.side__group-label {
  font-size: 0.72rem;
  color: var(--muted);
  margin: 8px 0 4px;
  font-weight: 600;
}

.side__item {
  display: block;
  width: 100%;
  text-align: left;
  padding: 9px 10px;
  border-radius: 12px;
  font-size: 0.86rem;
  color: var(--text);
}

.side__history-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
}

.side__new {
  font-size: 0.72rem;
  font-weight: 650;
  color: var(--teal);
}

.side__empty {
  font-size: 0.82rem;
  color: var(--muted);
  margin-top: 8px;
}

.side__item.is-active {
  background: var(--surface-hover);
  font-weight: 600;
}

.chat__empty {
  margin: auto;
  color: var(--muted);
  font-size: 0.92rem;
}

.chat__pending {
  opacity: 0.75;
}

@media (max-width: 980px) {
  .chat {
    grid-template-columns: 1fr;
  }

  .chat__side {
    display: none;
  }
}
</style>
