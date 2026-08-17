<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { motion } from 'motion-v'
import { ai, type AiChatOut } from '../lib/ai'
import { renderMarkdown } from '../lib/markdown'
import { useAuth } from '../stores/auth'

type Bubble = {
  id: string
  role: 'user' | 'assistant'
  html: string
  source?: string | null
  actions?: string[]
  pendingId?: string | null
  pendingLabel?: string | null
}

const auth = useAuth()
const draft = ref('')
const asking = ref(false)
const error = ref('')
const conversationId = ref<string | null>(null)
const focus = ref<string | null>('knowledge')
const messages = ref<Bubble[]>([])
const scroller = ref<HTMLElement | null>(null)

const starters = [
  'What is the purpose of the exit interview?',
  'What is in my Knowledge inbox?',
  'Show my open tickets',
  'Which systems are online?',
]

function html(text: string) {
  return renderMarkdown(text || '')
}

async function scrollDown() {
  await nextTick()
  if (scroller.value) scroller.value.scrollTop = scroller.value.scrollHeight
}

function push(role: Bubble['role'], text: string, extra: Partial<Bubble> = {}) {
  messages.value.push({
    id: `${Date.now()}-${messages.value.length}`,
    role,
    html: html(text),
    ...extra,
  })
  scrollDown()
}

async function send(text?: string, opts?: { confirmActionId?: string; cancelActionId?: string }) {
  const message = (text ?? draft.value).trim()
  if (!message || asking.value) return
  if (!auth.aiConnected) {
    error.value = 'MedCore AI is not connected. Sign out and sign in again while the gateway is running on port 8004.'
    return
  }
  error.value = ''
  draft.value = ''
  if (!opts?.confirmActionId && !opts?.cancelActionId) push('user', message)
  asking.value = true
  try {
    const out: AiChatOut = await ai.chat(message, conversationId.value, {
      confirmActionId: opts?.confirmActionId,
      cancelActionId: opts?.cancelActionId,
      focusSystem: focus.value,
    })
    conversationId.value = out.conversation_id || conversationId.value
    const body = out.content || out.error || 'No reply.'
    push('assistant', body, {
      source: out.source_system,
      actions: out.actions || [],
      pendingId: out.requires_confirmation ? out.pending_action?.action_id || null : null,
      pendingLabel: out.pending_action?.summary || null,
    })
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'MedCore AI did not answer'
  } finally {
    asking.value = false
  }
}

onMounted(() => {
  if (!messages.value.length) {
    push(
      'assistant',
      auth.aiConnected
        ? `Hello ${auth.firstName}. I am MedCore AI, signed in as you. I can search Knowledge, brief meetings, work your inbox, and reach Ticketing or HMS the same way the main app does.`
        : 'MedCore AI is offline. You can still use Discover Ask for library extracts. Start the gateway on port 8004 and sign in again to chat as yourself.',
    )
  }
})
</script>

<template>
  <section class="assistant">
    <header class="head">
      <div>
        <p class="eyebrow">MedCore AI</p>
        <h1>Assistant</h1>
        <p class="lede">
          You are in Knowledge, talking as {{ auth.user?.full_name || 'yourself' }}.
          Writes ask for confirmation first.
        </p>
      </div>
      <p class="chip" :class="auth.aiConnected ? 'on' : 'off'">
        <i />
        {{ auth.aiConnected ? 'Signed in to MedCore AI' : 'AI offline' }}
      </p>
    </header>

    <div class="focus">
      <button type="button" :class="{ on: !focus }" @click="focus = null">All systems</button>
      <button type="button" :class="{ on: focus === 'knowledge' }" @click="focus = 'knowledge'">Knowledge</button>
      <button type="button" :class="{ on: focus === 'ticketing' }" @click="focus = 'ticketing'">Ticketing</button>
      <button type="button" :class="{ on: focus === 'hms' }" @click="focus = 'hms'">HMS</button>
    </div>

    <div ref="scroller" class="thread">
      <article v-for="msg in messages" :key="msg.id" class="bubble" :class="msg.role">
        <div class="body" v-html="msg.html" />
        <p v-if="msg.source" class="src">{{ msg.source }}</p>
        <div v-if="msg.pendingId" class="confirm">
          <motion.button class="go" type="button" :whileHover="{ y: -1 }" @click="send('Approve', { confirmActionId: msg.pendingId })">
            Approve
          </motion.button>
          <button type="button" class="ghost" @click="send('Cancel', { cancelActionId: msg.pendingId })">Cancel</button>
        </div>
        <div v-else-if="msg.actions?.length" class="hints">
          <button v-for="act in msg.actions" :key="act" type="button" @click="send(act)">{{ act }}</button>
        </div>
      </article>
    </div>

    <div v-if="!messages.some((m) => m.role === 'user')" class="starters">
      <button v-for="s in starters" :key="s" type="button" @click="send(s)">{{ s }}</button>
    </div>

    <p v-if="error" class="err">{{ error }}</p>
    <form class="composer glass-strong" @submit.prevent="send()">
      <input v-model="draft" :placeholder="asking ? 'Working…' : 'Ask as you would in MedCore AI…'" :disabled="asking" />
      <motion.button class="go" type="submit" :disabled="asking || !draft.trim()" :whileHover="{ y: -1 }">
        {{ asking ? 'Asking…' : 'Send' }}
      </motion.button>
    </form>
  </section>
</template>

<style scoped>
.assistant {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
}
.head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; }
.eyebrow { margin: 0; color: var(--teal); font-weight: 650; letter-spacing: 0.04em; text-transform: uppercase; font-size: 0.72rem; }
h1 { margin: 2px 0 0; font-family: var(--font-display); letter-spacing: -0.04em; color: var(--ink); }
.lede { margin: 6px 0 0; color: var(--muted); max-width: 62ch; }
.chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  border-radius: 999px;
  padding: 7px 12px;
  border: 1px solid var(--line);
  font-size: 0.78rem;
  font-weight: 600;
}
.chip i { width: 8px; height: 8px; border-radius: 50%; background: #94a3b8; }
.chip.on { color: var(--teal); }
.chip.on i { background: #14b8a6; }
.chip.off { color: #c2410c; }
.chip.off i { background: #c2410c; }
.focus { display: flex; flex-wrap: wrap; gap: 8px; }
.focus button, .starters button, .hints button, .ghost {
  border-radius: 999px;
  padding: 7px 12px;
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--text);
  font-size: 0.8rem;
}
.focus button.on { background: var(--pill-bg); color: var(--pill-fg); border-color: transparent; }
.thread {
  flex: 1;
  min-height: 0;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-right: 4px;
}
.bubble { max-width: 72ch; border-radius: 20px; padding: 12px 14px; }
.bubble.user { align-self: flex-end; background: var(--pill-bg); color: var(--pill-fg); }
.bubble.assistant { background: var(--surface-soft); color: var(--text); }
.body :deep(p) { margin: 0 0 8px; }
.body :deep(p:last-child) { margin: 0; }
.src { margin: 8px 0 0; font-size: 0.72rem; color: var(--muted); }
.confirm, .hints, .starters { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.composer {
  display: flex;
  gap: 10px;
  align-items: center;
  border-radius: 999px;
  padding: 8px 8px 8px 16px;
}
.composer input {
  flex: 1;
  border: 0;
  background: transparent;
  color: var(--text);
  outline: none;
  padding: 10px 0;
}
.go {
  border-radius: 999px;
  padding: 10px 18px;
  background: var(--cta-bg);
  color: var(--cta-fg);
  font-weight: 600;
}
.err { color: #dc2626; font-size: 0.85rem; margin: 0; }
</style>
