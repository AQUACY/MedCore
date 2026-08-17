<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { AnimatePresence, motion } from 'motion-v'
import { api, type AskOut, type EventListItem } from '../lib/api'
import { renderMarkdown } from '../lib/markdown'
import { useAuth } from '../stores/auth'

const props = withDefaults(
  defineProps<{
    eventId?: number | null
    eventTitle?: string
    lockEvent?: boolean
    showQuestion?: boolean
    showSearch?: boolean
    compact?: boolean
  }>(),
  { lockEvent: false, showQuestion: true, showSearch: false, compact: false },
)

const emit = defineEmits<{ search: [] }>()

const question = defineModel<string>('question', { default: '' })
const auth = useAuth()
const router = useRouter()
const events = ref<EventListItem[]>([])
const tagged = ref<EventListItem | null>(null)
const pickerOpen = ref(false)
const filter = ref('')
const template = ref<File | null>(null)
const templateInput = ref<HTMLInputElement | null>(null)
const asking = ref(false)
const error = ref('')
const result = ref<AskOut | null>(null)
const llmReady = ref(false)
const llmChecked = ref(false)
const llmModel = ref('')
const llmWarm = ref(false)
const semanticReady = ref(false)

const filteredEvents = computed(() => {
  const needle = filter.value.trim().toLowerCase()
  if (!needle) return events.value
  return events.value.filter((item) => item.title.toLowerCase().includes(needle) || item.kind.includes(needle))
})

const placeholder = computed(() => {
  if (tagged.value || props.lockEvent) return 'Ask for a brief, or a question about this meeting…'
  return 'Ask a question, or tag a meeting for a brief…'
})

const html = computed(() => (result.value?.answer ? renderMarkdown(result.value.answer) : ''))

const eventId = computed(() => (props.lockEvent ? props.eventId || null : tagged.value?.id || null))
const eventLabel = computed(() => {
  if (props.lockEvent) return props.eventTitle || 'This meeting'
  return tagged.value?.title || ''
})

async function refreshStatus() {
  if (!auth.canAsk) return
  try {
    const status = await api.askStatus()
    llmReady.value = !!(status.llm || status.online)
    llmModel.value = status.model
    llmWarm.value = !!status.warm
    semanticReady.value = status.semantic
  } catch {
    llmReady.value = false
  } finally {
    llmChecked.value = true
  }
}

let statusTimer: number | undefined
onMounted(async () => {
  if (auth.canAsk) {
    await refreshStatus()
    statusTimer = window.setInterval(refreshStatus, 20_000)
  }
  if (!props.lockEvent) {
    try {
      events.value = await api.events()
    } catch {
      events.value = []
    }
  }
})
onUnmounted(() => {
  if (statusTimer) window.clearInterval(statusTimer)
})

watch(
  () => [props.eventId, props.lockEvent, events.value] as const,
  () => {
    if (props.lockEvent) return
    const id = props.eventId
    if (!id) return
    const match = events.value.find((item) => item.id === id)
    if (match) tagged.value = match
  },
  { immediate: true },
)

function tag(item: EventListItem) {
  tagged.value = item
  pickerOpen.value = false
  filter.value = ''
}

function clearTag() {
  tagged.value = null
}

function onTemplate(ev: Event) {
  const input = ev.target as HTMLInputElement
  template.value = input.files?.[0] || null
}

function clearTemplate() {
  template.value = null
  if (templateInput.value) templateInput.value.value = ''
}

async function ask() {
  if (!auth.canAsk) return
  asking.value = true
  error.value = ''
  result.value = null
  try {
    result.value = await api.ask({
      q: question.value.trim(),
      eventId: eventId.value,
      template: template.value,
    })
    await refreshStatus()
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not ask'
  } finally {
    asking.value = false
  }
}

function download(format: 'docx' | 'pdf') {
  if (!result.value?.export_id) return
  const base = (result.value.event_title || 'brief').replace(/[^\w.-]+/g, '_')
  api.downloadAskExport(result.value.export_id, format, `${base}.${format}`)
}

function openCitation(cite: { document_id: string; page: number | null; section: string | null; paragraph: string | null }) {
  if (cite.document_id.startsWith('event:')) return
  const q = cite.section || cite.paragraph?.slice(0, 80) || ''
  router.push({
    path: `/documents/${encodeURIComponent(cite.document_id)}`,
    query: {
      ...(cite.page ? { page: String(cite.page) } : {}),
      ...(q ? { q } : {}),
    },
  })
}
</script>

<template>
  <div class="composer" :class="{ compact }">
    <div v-if="showQuestion" class="ask" :class="{ 'glass-strong': !compact }">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
      <input
        v-model="question"
        :placeholder="placeholder"
        @keydown.enter="showSearch && !eventId ? emit('search') : ask()"
      />
      <motion.button
        v-if="showSearch"
        class="go"
        type="button"
        :whileHover="{ y: -1 }"
        :whilePress="{ scale: 0.98 }"
        @click="emit('search')"
      >Search</motion.button>
      <motion.button
        class="go ghost"
        type="button"
        :whileHover="{ y: -1 }"
        :whilePress="{ scale: 0.98 }"
        @click="ask"
        :disabled="asking || !auth.canAsk"
      >{{ asking ? 'Asking…' : 'Ask' }}</motion.button>
    </div>

    <div class="tools">
      <div v-if="!lockEvent" class="picker-wrap">
        <button v-if="tagged" type="button" class="chip on" @click="clearTag">{{ tagged.title }} ×</button>
        <button v-else type="button" class="chip" @click="pickerOpen = !pickerOpen">Tag a meeting</button>
        <div v-if="pickerOpen" class="menu glass-strong">
          <input v-model="filter" placeholder="Find a meeting…" />
          <p v-if="!filteredEvents.length" class="empty">No meetings yet.</p>
          <button v-for="item in filteredEvents" :key="item.id" type="button" @click="tag(item)">
            <b>{{ item.title }}</b>
            <span>{{ item.scheduled_on || 'Date TBC' }}</span>
          </button>
        </div>
      </div>
      <span v-else class="chip on static">{{ eventLabel }}</span>
      <label class="chip filechip">
        {{ template ? template.name : 'Brief template' }}
        <input
          ref="templateInput"
          type="file"
          accept=".pdf,.docx,.doc,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          @change="onTemplate"
        />
      </label>
      <button v-if="template" type="button" class="chip" @click="clearTemplate">Remove template</button>
      <span class="chip status-chip" :class="llmReady ? 'on' : llmChecked ? 'off' : ''">
        <i />
        <template v-if="!llmChecked">Checking model…</template>
        <template v-else-if="llmReady">{{ llmWarm ? 'Model online' : 'Model online, loading' }} · {{ llmModel || 'local' }}</template>
        <template v-else>Model offline — extracts only</template>
      </span>
      <motion.button
        v-if="!showQuestion"
        class="go"
        type="button"
        :whileHover="{ y: -1 }"
        :whilePress="{ scale: 0.98 }"
        :disabled="asking || !auth.canAsk"
        @click="ask"
      >{{ asking ? 'Writing…' : 'Ask for a brief' }}</motion.button>
    </div>
    <p v-if="!compact" class="hint">
      Tag a meeting to brief its slides, minutes, and attendance.
      Add a Word or PDF template if you want the brief in that structure — then download Word or PDF to edit.
      <span v-if="!semanticReady && llmReady"> Library answers use keyword search until embeddings are ready.</span>
    </p>

    <p v-if="error" class="err">{{ error }}</p>

    <AnimatePresence>
      <motion.section
        v-if="result"
        class="answer glass-strong"
        :initial="{ opacity: 0, transform: 'translateY(10px)' }"
        :animate="{ opacity: 1, transform: 'translateY(0px)' }"
        :exit="{ opacity: 0, transform: 'translateY(-8px)' }"
        :transition="{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }"
      >
        <div class="answer__h">
          <div>
            <p class="eyebrow">Assistant</p>
            <h3>{{ result.event_title || 'Answer' }}</h3>
            <p class="meta">
              {{ result.llm_used ? `Written by ${llmModel || 'the local model'}` : 'Extract from files — the model did not rewrite this' }}
              <span v-if="result.template_used"> · Template applied</span>
            </p>
          </div>
          <div v-if="result.export_id" class="downloads">
            <motion.button class="go" type="button" :whileHover="{ y: -1 }" @click="download('docx')">Word</motion.button>
            <motion.button class="go ghost" type="button" :whileHover="{ y: -1 }" @click="download('pdf')">PDF</motion.button>
          </div>
        </div>
        <article class="brief" v-html="html" />
        <div v-if="result.citations.length" class="cites">
          <p class="cite-h">Sources — file, paragraph, and page</p>
          <button
            v-for="cite in result.citations"
            :key="cite.document_id"
            type="button"
            class="cite"
            :disabled="cite.document_id.startsWith('event:')"
            @click="openCitation(cite)"
          >
            <b>{{ cite.title }}</b>
            <small>
              {{ cite.file || cite.document_id }}
              <template v-if="cite.page"> · p.{{ cite.page }}</template>
              <template v-if="cite.section"> · {{ cite.section }}</template>
            </small>
            <span v-if="cite.paragraph" class="para">{{ cite.paragraph }}</span>
          </button>
        </div>
      </motion.section>
    </AnimatePresence>
  </div>
</template>

<style scoped>
.composer { display: flex; flex-direction: column; gap: 10px; }
.ask {
  display: flex;
  align-items: center;
  gap: 10px;
  border-radius: 999px;
  padding: 8px 8px 8px 16px;
}
.compact .ask {
  border: 1px solid var(--line);
  background: var(--surface-soft);
}
.ask svg { width: 18px; height: 18px; color: var(--muted); flex-shrink: 0; }
.ask input {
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
.go.ghost {
  background: var(--bubble-action-bg);
  color: var(--bubble-action-fg);
}
.tools { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.chip {
  border-radius: 999px;
  padding: 7px 12px;
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--text);
  font-size: 0.82rem;
  font-weight: 550;
}
.chip.on { background: var(--pill-bg); color: var(--pill-fg); border-color: transparent; }
.chip.static { cursor: default; }
.status-chip { display: inline-flex; align-items: center; gap: 7px; cursor: default; }
.status-chip i { width: 8px; height: 8px; border-radius: 50%; background: #94a3b8; }
.status-chip.on { color: var(--teal); border-color: color-mix(in srgb, var(--teal) 35%, var(--line)); }
.status-chip.on i { background: #14b8a6; }
.status-chip.off { color: #c2410c; border-color: #fdba74; }
.status-chip.off i { background: #c2410c; }
.filechip { position: relative; overflow: hidden; cursor: pointer; }
.filechip input { position: absolute; inset: 0; opacity: 0; cursor: pointer; }
.picker-wrap { position: relative; }
.menu {
  position: absolute;
  z-index: 8;
  top: calc(100% + 8px);
  left: 0;
  min-width: 280px;
  border-radius: 18px;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 280px;
  overflow: auto;
}
.menu input {
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 12px;
  padding: 8px 10px;
}
.menu button {
  text-align: left;
  display: flex;
  flex-direction: column;
  padding: 8px;
  border-radius: 12px;
  color: var(--text);
}
.menu button:hover { background: var(--surface-hover); }
.menu span, .empty { color: var(--muted); font-size: 0.75rem; }
.hint { margin: 0; color: var(--muted); font-size: 0.8rem; max-width: 62ch; }
.err { color: #dc2626; font-size: 0.85rem; margin: 0; }
.answer { border-radius: 24px; padding: 18px; display: flex; flex-direction: column; gap: 12px; }
.answer__h { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; }
.eyebrow { margin: 0; color: var(--teal); font-weight: 650; text-transform: uppercase; font-size: 0.72rem; letter-spacing: 0.04em; }
h3 { margin: 2px 0 0; font-family: var(--font-display); letter-spacing: -0.03em; color: var(--ink); }
.meta { margin: 4px 0 0; color: var(--muted); font-size: 0.78rem; }
.downloads { display: flex; gap: 8px; }
.brief :deep(h1), .brief :deep(h2), .brief :deep(h3) {
  font-family: var(--font-display);
  letter-spacing: -0.03em;
  color: var(--ink);
}
.brief :deep(p), .brief :deep(li) { font-size: 0.88rem; color: var(--text); }
.cites { display: flex; flex-direction: column; gap: 8px; }
.cite-h { margin: 0; color: var(--muted); font-size: 0.75rem; font-weight: 650; letter-spacing: 0.03em; text-transform: uppercase; }
.cite {
  border-radius: 16px;
  padding: 10px 12px;
  background: var(--surface-soft);
  color: var(--text);
  display: flex;
  flex-direction: column;
  gap: 4px;
  text-align: left;
  font-size: 0.82rem;
}
.cite b { font-weight: 650; }
.cite small { color: var(--muted); }
.cite .para { color: var(--muted); font-size: 0.78rem; line-height: 1.4; }
@media (max-width: 720px) {
  .answer__h { flex-direction: column; }
}
</style>
