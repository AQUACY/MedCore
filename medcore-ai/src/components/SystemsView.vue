<script setup lang="ts">
import { ref, watch } from 'vue'
import { motion } from 'motion-v'
import { api, type BrainStatus, type LiveSystem } from '../lib/api'

export type { LiveSystem }

const props = defineProps<{
  isDark?: boolean
  systems: LiveSystem[]
  brain?: BrainStatus | null
  loading?: boolean
  error?: string | null
  canManage?: boolean
}>()

const emit = defineEmits<{
  (e: 'toggle-theme'): void
  (e: 'refresh'): void
}>()

const urls = ref<Record<string, string>>({})
const ollamaUrl = ref('')
const ollamaModel = ref('')
const busy = ref<Record<string, string>>({})
const notice = ref<Record<string, string>>({})
const showSteps = ref(false)

watch(
  () => props.systems,
  (rows) => {
    for (const s of rows) {
      urls.value[s.system_id] = s.base_url || ''
    }
  },
  { immediate: true, deep: true }
)

watch(
  () => props.brain,
  (b) => {
    if (!b) return
    ollamaUrl.value = b.base_url
    ollamaModel.value = b.model
  },
  { immediate: true }
)

function statusLabel(status: string) {
  if (status === 'online') return 'Online'
  if (status === 'degraded') return 'Degraded'
  if (status === 'offline') return 'Offline'
  if (status === 'idle') return 'Idle'
  return 'Planned'
}

async function saveSystem(sys: LiveSystem) {
  busy.value[sys.system_id] = 'save'
  notice.value[sys.system_id] = ''
  try {
    await api.saveSystem(sys.system_id, urls.value[sys.system_id] || '')
    notice.value[sys.system_id] = 'Saved. Health check ran against that URL.'
    emit('refresh')
  } catch (e: any) {
    notice.value[sys.system_id] = e?.message || 'Could not save'
  } finally {
    busy.value[sys.system_id] = ''
  }
}

async function testSystem(sys: LiveSystem) {
  busy.value[sys.system_id] = 'test'
  notice.value[sys.system_id] = ''
  try {
    const next = await api.probeSystem(sys.system_id)
    notice.value[sys.system_id] = `${next.name} is ${statusLabel(next.status).toLowerCase()}.`
    emit('refresh')
  } catch (e: any) {
    notice.value[sys.system_id] = e?.message || 'Probe failed'
  } finally {
    busy.value[sys.system_id] = ''
  }
}

async function saveBrain() {
  busy.value.brain = 'save'
  notice.value.brain = ''
  try {
    await api.saveBrain({ base_url: ollamaUrl.value, model: ollamaModel.value })
    notice.value.brain = 'Saved. New chats use this Ollama URL and model.'
    emit('refresh')
  } catch (e: any) {
    notice.value.brain = e?.message || 'Could not save'
  } finally {
    busy.value.brain = ''
  }
}

async function warmBrain() {
  busy.value.brain = 'warm'
  notice.value.brain = ''
  try {
    const out = await api.preloadBrain()
    notice.value.brain = out.ok
      ? `Model warmed · ${out.processor || out.status}`
      : 'Ollama did not load the model. Is it running?'
    emit('refresh')
  } catch (e: any) {
    notice.value.brain = e?.message || 'Warm failed'
  } finally {
    busy.value.brain = ''
  }
}
</script>

<template>
  <section class="systems">
    <header class="systems__header">
      <div>
        <div class="systems__eyebrow">Connector registry</div>
        <h1 class="systems__title">Connected systems</h1>
        <p class="systems__sub">
          Point MedCore AI at each standalone app. Ticketing is the app on port 8006 — this gateway stays on 8004.
        </p>
      </div>
      <div class="systems__actions">
        <button class="theme-toggle glass" type="button" @click="emit('refresh')">Refresh</button>
        <button class="theme-toggle glass" type="button" @click="emit('toggle-theme')">
          <span class="theme-toggle__icon">{{ isDark ? '☀' : '☾' }}</span>
          {{ isDark ? 'Light' : 'Dark' }}
        </button>
      </div>
    </header>

    <p v-if="loading" class="systems__msg">Loading registry…</p>
    <p v-else-if="error" class="systems__msg systems__msg--error">{{ error }}</p>

    <motion.article
      v-if="brain"
      class="card glass-strong brain"
      :initial="{ opacity: 0, y: 18 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ type: 'spring', stiffness: 240, damping: 22 }"
    >
      <div class="card__top">
        <div class="card__badge" style="background: #0f766e18; color: var(--teal)">Brain</div>
        <div class="card__status" :data-status="brain.status === 'online' && brain.processor.includes('GPU') ? 'online' : brain.status">
          <i />
          {{ statusLabel(brain.status) }} · {{ brain.processor }}
        </div>
      </div>
      <h2>Ollama</h2>
      <p>{{ brain.gpu_hint }}</p>

      <div v-if="canManage" class="card__form">
        <label>
          Ollama URL
          <input v-model="ollamaUrl" placeholder="http://127.0.0.1:11434" />
        </label>
        <label>
          Model
          <select v-if="brain.models.length" v-model="ollamaModel">
            <option v-for="m in brain.models" :key="m" :value="m">{{ m }}</option>
          </select>
          <input v-else v-model="ollamaModel" placeholder="llama3.2:latest" />
        </label>
        <div class="card__btns">
          <button type="button" class="btn btn--ink" :disabled="!!busy.brain" @click="saveBrain">
            {{ busy.brain === 'save' ? 'Saving…' : 'Save' }}
          </button>
          <button type="button" class="btn" :disabled="!!busy.brain" @click="warmBrain">
            {{ busy.brain === 'warm' ? 'Warming…' : 'Warm model' }}
          </button>
          <button type="button" class="btn" @click="showSteps = !showSteps">
            {{ showSteps ? 'Hide reboot steps' : 'After reboot' }}
          </button>
        </div>
        <p v-if="notice.brain" class="card__notice">{{ notice.brain }}</p>
      </div>
      <p v-else class="card__hint">Ask an admin to change the model or Ollama URL.</p>

      <ol v-if="showSteps" class="card__steps">
        <li v-for="step in brain.reboot_steps" :key="step">{{ step }}</li>
      </ol>
    </motion.article>

    <div class="systems__grid">
      <motion.article
        v-for="(sys, i) in systems"
        :key="sys.system_id"
        class="card glass-strong"
        :initial="{ opacity: 0, y: 18 }"
        :animate="{ opacity: 1, y: 0 }"
        :transition="{ delay: 0.04 + i * 0.07, type: 'spring', stiffness: 240, damping: 22 }"
      >
        <div class="card__top">
          <div class="card__badge" :style="{ background: `${sys.accent}18`, color: sys.accent }">
            {{ sys.short }}
          </div>
          <div class="card__status" :data-status="sys.status">
            <i />
            {{ statusLabel(sys.status) }}
          </div>
        </div>
        <h2>{{ sys.name }}</h2>
        <p>{{ sys.description }}</p>
        <p class="card__hint">{{ sys.hint }}</p>
        <p v-if="!sys.connector_ready" class="card__hint">
          Health check only for now — chat tools for this app are not wired yet.
        </p>

        <div v-if="canManage" class="card__form">
          <label>
            Base URL
            <input
              v-model="urls[sys.system_id]"
              :placeholder="sys.placeholder || 'http://127.0.0.1:8006'"
            />
          </label>
          <div class="card__btns">
            <button type="button" class="btn btn--ink" :disabled="!!busy[sys.system_id]" @click="saveSystem(sys)">
              {{ busy[sys.system_id] === 'save' ? 'Saving…' : 'Save' }}
            </button>
            <button type="button" class="btn" :disabled="!!busy[sys.system_id]" @click="testSystem(sys)">
              {{ busy[sys.system_id] === 'test' ? 'Testing…' : 'Test' }}
            </button>
          </div>
          <p v-if="notice[sys.system_id]" class="card__notice">{{ notice[sys.system_id] }}</p>
        </div>
        <p v-else class="card__url">{{ sys.base_url || 'No URL configured' }}</p>

        <div class="card__caps-label">Capabilities</div>
        <ul>
          <li v-for="cap in sys.capabilities" :key="cap">
            <span>✓</span>
            {{ cap }}
          </li>
        </ul>
      </motion.article>
    </div>
  </section>
</template>

<style scoped>
.systems {
  height: 100%;
  overflow: auto;
  padding: 8px 4px 16px;
}

.systems__header {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
}

.systems__actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.systems__eyebrow {
  font-size: 0.75rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--muted);
  font-weight: 650;
}

.systems__title {
  margin: 8px 0 0;
  font-family: var(--font-display);
  font-size: clamp(1.6rem, 3vw, 2.1rem);
  letter-spacing: -0.03em;
  color: var(--ink);
}

.systems__sub {
  margin: 10px 0 0;
  max-width: 38rem;
  color: var(--muted);
  line-height: 1.5;
}

.systems__msg {
  margin: 16px 0 0;
  color: var(--muted);
}

.systems__msg--error {
  color: #dc2626;
}

.brain {
  margin-top: 24px;
}

.systems__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
  margin-top: 14px;
}

.card {
  border-radius: var(--radius-lg);
  padding: 20px;
}

.card__top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}

.card__badge {
  padding: 7px 11px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 650;
}

.card__status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.78rem;
  color: var(--muted);
  font-weight: 550;
}

.card__status i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--status-idle);
}

.card__status[data-status='online'] {
  color: var(--teal);
}

.card__status[data-status='online'] i {
  background: var(--teal-bright);
}

.card__status[data-status='offline'] {
  color: #dc2626;
}

.card__status[data-status='offline'] i {
  background: #dc2626;
}

.card h2 {
  margin: 0;
  font-size: 1.15rem;
  letter-spacing: -0.02em;
  color: var(--text);
}

.card p {
  margin: 8px 0 0;
  color: var(--muted);
  font-size: 0.9rem;
  line-height: 1.45;
}

.card__hint,
.card__url {
  margin-top: 8px;
  font-size: 0.82rem;
  color: var(--muted);
}

.card__form {
  display: grid;
  gap: 10px;
  margin-top: 16px;
}

.card__form label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 0.78rem;
  font-weight: 550;
  color: var(--muted);
}

.card__form input,
.card__form select {
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 14px;
  padding: 10px 12px;
  outline: none;
}

.card__form input:focus,
.card__form select:focus {
  border-color: var(--teal-bright);
}

.card__btns {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.btn {
  border-radius: 999px;
  padding: 8px 12px;
  font-size: 0.82rem;
  font-weight: 550;
  color: var(--text);
  background: var(--surface-hover);
}

.btn--ink {
  background: var(--cta-bg);
  color: var(--cta-fg);
}

.btn:disabled {
  opacity: 0.65;
}

.card__notice {
  color: var(--teal) !important;
  font-size: 0.82rem !important;
}

.card__steps {
  margin: 14px 0 0;
  padding-left: 1.15rem;
  color: var(--muted);
  font-size: 0.84rem;
  line-height: 1.5;
  display: grid;
  gap: 6px;
}

.card__caps-label {
  margin-top: 18px;
  margin-bottom: 8px;
  font-size: 0.72rem;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--muted);
  font-weight: 650;
}

.card ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 8px;
}

.card li {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  font-size: 0.88rem;
  color: var(--text);
}

.card li span {
  color: var(--teal);
  font-weight: 700;
}

@media (max-width: 960px) {
  .systems__grid {
    grid-template-columns: 1fr;
  }
}
</style>
