<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { motion } from 'motion-v'

const props = defineProps<{
  modelValue: string
  placeholder?: string
  busy?: boolean
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
  (e: 'submit', text: string): void
  (e: 'stop'): void
}>()

const textarea = ref<HTMLTextAreaElement | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const files = ref<File[]>([])
const listening = ref(false)
const speechError = ref('')
let recognition: { stop: () => void; start: () => void; onresult: any; onerror: any; onend: any } | null = null

function resize() {
  const el = textarea.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 180)}px`
}

watch(
  () => props.modelValue,
  async () => {
    await nextTick()
    resize()
  }
)

function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    onSubmit()
  }
}

async function fileNote(list: File[]): Promise<string> {
  if (!list.length) return ''
  const parts: string[] = []
  for (const f of list.slice(0, 6)) {
    const textLike = /\.(txt|md|csv|log|json)$/i.test(f.name) && f.size < 80_000
    if (textLike) {
      const body = (await f.text()).slice(0, 4000)
      parts.push(`Attached file “${f.name}”:\n${body}`)
    } else {
      parts.push(`Attached file “${f.name}” (${Math.max(1, Math.round(f.size / 1024))} KB).`)
    }
  }
  return `\n\n${parts.join('\n\n')}`
}

async function onSubmit() {
  if (props.busy) {
    emit('stop')
    return
  }
  const note = await fileNote(files.value)
  const text = `${props.modelValue.trim()}${note}`.trim()
  if (!text) return
  files.value = []
  emit('submit', text)
}

function pickFiles() {
  fileInput.value?.click()
}

function onFiles(e: Event) {
  const input = e.target as HTMLInputElement
  const next = Array.from(input.files || [])
  files.value = [...files.value, ...next].slice(0, 6)
  input.value = ''
}

function removeFile(name: string) {
  files.value = files.value.filter((f) => f.name !== name)
}

function toggleSpeech() {
  speechError.value = ''
  const Ctor = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
  if (!Ctor) {
    speechError.value = 'Voice input needs Chrome or Edge on this machine.'
    return
  }
  if (listening.value) {
    recognition?.stop()
    listening.value = false
    return
  }
  recognition = new Ctor()
  recognition.continuous = true
  recognition.interimResults = true
  recognition.lang = navigator.language || 'en-GB'
  recognition.onresult = (ev: any) => {
    let finalChunk = ''
    for (let i = ev.resultIndex; i < ev.results.length; i++) {
      const piece = ev.results[i][0]?.transcript || ''
      if (ev.results[i].isFinal) finalChunk += piece
    }
    if (finalChunk.trim()) {
      const prefix = props.modelValue.trim()
      emit('update:modelValue', prefix ? `${prefix} ${finalChunk.trim()}` : finalChunk.trim())
    }
  }
  recognition.onerror = (ev: any) => {
    listening.value = false
    if (ev.error === 'not-allowed') speechError.value = 'Microphone permission was blocked.'
    else if (ev.error !== 'aborted') speechError.value = 'Could not hear that. Try again.'
  }
  recognition.onend = () => {
    listening.value = false
  }
  listening.value = true
  recognition.start()
}

onBeforeUnmount(() => recognition?.stop())
</script>

<template>
  <motion.div
    class="composer glass-strong"
    :class="{ 'is-busy': busy, 'is-listening': listening }"
    :initial="{ y: 16, opacity: 0 }"
    :animate="{ y: 0, opacity: 1 }"
    :transition="{ type: 'spring', stiffness: 280, damping: 24 }"
  >
    <input
      ref="fileInput"
      class="composer__file"
      type="file"
      multiple
      accept=".txt,.md,.csv,.log,.json,.pdf,.png,.jpg,.jpeg,.gif,.webp,.doc,.docx,.xls,.xlsx"
      @change="onFiles"
    />
    <button class="composer__plus" type="button" aria-label="Attach files" title="Attach files" @click="pickFiles">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
        <path d="M12 5v14M5 12h14" />
      </svg>
    </button>
    <div class="composer__field">
      <div v-if="files.length" class="composer__chips">
        <span v-for="f in files" :key="f.name" class="composer__chip">
          {{ f.name }}
          <button type="button" :aria-label="`Remove ${f.name}`" @click="removeFile(f.name)">×</button>
        </span>
      </div>
      <textarea
        ref="textarea"
        class="composer__input"
        rows="1"
        :value="modelValue"
        :placeholder="placeholder || 'Ask MedCore AI…'"
        :disabled="busy"
        @input="emit('update:modelValue', ($event.target as HTMLTextAreaElement).value)"
        @keydown="onKey"
      />
      <div v-if="speechError" class="composer__hint">{{ speechError }}</div>
    </div>
    <button
      class="composer__mic"
      type="button"
      :class="{ 'is-on': listening }"
      :aria-label="listening ? 'Stop listening' : 'Voice input'"
      :title="listening ? 'Stop listening' : 'Speak — text appears in the box'"
      @click="toggleSpeech"
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
        <path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z" />
        <path d="M19 10v1a7 7 0 0 1-14 0v-1M12 18v3" />
      </svg>
    </button>
    <motion.button
      class="composer__send"
      :class="{ 'is-stop': busy }"
      type="button"
      :aria-label="busy ? 'Stop' : 'Send'"
      :title="busy ? 'Stop' : 'Send'"
      :whileHover="{ scale: 1.06 }"
      :whilePress="{ scale: 0.92 }"
      @click="onSubmit"
    >
      <svg v-if="busy" viewBox="0 0 24 24" fill="currentColor">
        <rect x="7" y="7" width="10" height="10" rx="1.5" />
      </svg>
      <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M5 12h14M13 6l6 6-6 6" />
      </svg>
    </motion.button>
  </motion.div>
</template>

<style scoped>
.composer {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 10px 12px 10px 14px;
  border-radius: 28px;
  width: 100%;
}

.composer__file {
  display: none;
}

.composer__plus,
.composer__mic {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  color: var(--muted);
  flex-shrink: 0;
  margin-bottom: 2px;
}

.composer__plus:hover,
.composer__mic:hover {
  background: var(--surface-hover);
  color: var(--text);
}

.composer__mic.is-on {
  color: #fff;
  background: #0f766e;
  box-shadow: 0 0 0 4px rgba(15, 118, 110, 0.18);
}

.composer__plus svg,
.composer__mic svg,
.composer__send svg {
  width: 18px;
  height: 18px;
}

.composer__field {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.composer__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.composer__chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  padding: 4px 8px;
  border-radius: 999px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  font-size: 0.75rem;
  color: var(--text);
}

.composer__chip button {
  color: var(--muted);
  font-size: 0.95rem;
  line-height: 1;
}

.composer__input {
  width: 100%;
  border: none;
  outline: none;
  background: transparent;
  font-size: 0.98rem;
  color: var(--text);
  min-width: 0;
  resize: none;
  line-height: 1.45;
  max-height: 180px;
  overflow-y: auto;
  font-family: inherit;
}

.composer__input::placeholder {
  color: var(--placeholder);
}

.composer__hint {
  font-size: 0.75rem;
  color: var(--muted);
}

.composer__send {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  background: linear-gradient(145deg, #1a3d38, #071412);
  color: #ecfffb;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  box-shadow: var(--shadow-soft);
}

.composer__send.is-stop {
  background: #7f1d1d;
}
</style>
