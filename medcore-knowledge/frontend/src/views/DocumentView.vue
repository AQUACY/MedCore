<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { motion } from 'motion-v'
import { api, type DocumentDetail, type RelatedItem } from '../lib/api'
import { renderMarkdown } from '../lib/markdown'
import { useAuth } from '../stores/auth'

const props = defineProps<{ documentRef: string }>()
const router = useRouter()
const route = useRoute()
const auth = useAuth()
const doc = ref<DocumentDetail | null>(null)
const error = ref('')
const busy = ref('')
const comment = ref('')
const change = ref('')
const find = ref('')
const related = ref<RelatedItem[]>([])
const relTypes = ref<{ code: string; name: string }[]>([])
const relType = ref('related_to')
const relTo = ref('')
const sourcePage = computed(() => {
  const raw = route.query.page
  const value = Number(Array.isArray(raw) ? raw[0] : raw)
  return Number.isFinite(value) && value > 0 ? value : null
})
const linked = computed(() => related.value.filter((item) => item.kind === 'linked'))
const similar = computed(() => related.value.filter((item) => item.kind === 'similar'))

const html = computed(() => {
  const raw = doc.value?.markdown_body ? renderMarkdown(doc.value.markdown_body) : ''
  const needle = find.value.trim()
  if (!needle) return raw
  const esc = needle.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return raw.replace(new RegExp(esc, 'gi'), (match) => `<mark>${match}</mark>`)
})
const versionLabel = computed(() => doc.value?.latest_version?.version_label || doc.value?.current_version?.version_label || '1.0')
const acting = computed(() => doc.value?.workflow?.stages.find((s) => s.can_act) || null)
const canSubmit = computed(() => {
  const state = doc.value?.latest_version?.lifecycle_state
  return state === 'draft' || state === 'revision_required'
})
const canPublish = computed(() => doc.value?.latest_version?.lifecycle_state === 'approved')
const scanPending = computed(() => {
  const status = doc.value?.latest_version?.processing_status
  return status === 'ocr_unavailable' || status === 'processing' || status === 'queued'
})
const bodyHtml = computed(() => {
  if (doc.value?.latest_version?.processing_status === 'ocr_unavailable') {
    return '<p>This file is a scan. The original is stored — download it to read the pages. Indexing needs OCR before the text can appear here or in Ask.</p>'
  }
  return html.value
})

function applyLocate() {
  const raw = route.query.q
  const q = typeof raw === 'string' ? raw : Array.isArray(raw) ? raw[0] : ''
  if (q) find.value = q
}

async function loadRelated() {
  try {
    const [graph, types] = await Promise.all([
      api.related(props.documentRef),
      auth.canRelate ? api.relationshipTypes() : Promise.resolve([]),
    ])
    related.value = graph.items
    if (types.length) relTypes.value = types
  } catch {
    related.value = []
  }
}

async function load() {
  error.value = ''
  applyLocate()
  try {
    doc.value = await api.document(props.documentRef)
    await loadRelated()
    await nextTick()
    document.querySelector('mark')?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Not found'
  }
}

async function addLink() {
  if (!relTo.value.trim()) return
  busy.value = 'relate'
  error.value = ''
  try {
    const graph = await api.addRelated(props.documentRef, { to_ref: relTo.value.trim(), type_code: relType.value })
    related.value = graph.items
    relTo.value = ''
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not relate'
  } finally {
    busy.value = ''
  }
}

async function unlink(item: RelatedItem) {
  if (!item.id) return
  busy.value = 'unrelate'
  try {
    const graph = await api.removeRelated(props.documentRef, item.id)
    related.value = graph.items
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not remove'
  } finally {
    busy.value = ''
  }
}

onMounted(load)
watch(() => props.documentRef, load)
watch(() => route.query, applyLocate)

async function run(label: string, fn: () => Promise<DocumentDetail>) {
  busy.value = label
  error.value = ''
  try {
    doc.value = await fn()
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Action failed'
  } finally {
    busy.value = ''
  }
}

async function removeDoc() {
  if (!doc.value) return
  if (!confirm(`Remove ${doc.value.document_ref}? Staff will no longer see it.`)) return
  busy.value = 'delete'
  try {
    await api.deleteDocument(doc.value.document_ref)
    router.push('/')
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not remove'
  } finally {
    busy.value = ''
  }
}

async function onFile(ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file || !doc.value) return
  await run('upload', () => api.upload(doc.value!.document_ref, versionLabel.value, file))
  input.value = ''
}
</script>

<template>
  <div v-if="error && !doc" class="pad">{{ error }}</div>
  <div v-else-if="doc" class="page k-scroll">
    <button class="back" type="button" @click="router.push('/')">← Library</button>
    <p v-if="doc.sample_disclaimer" class="sample">Sample data — not actual hospital policy.</p>
    <div class="banner glass-strong">
      <div>
        <div class="ref">{{ doc.document_ref }}</div>
        <h1>{{ doc.title }}</h1>
        <p>{{ doc.department }} · {{ doc.document_type }} · {{ doc.classification }}</p>
      </div>
      <div class="authority">
        <span class="k-status" :class="doc.current_version?.lifecycle_state || doc.lifecycle_state">
          Current effective version: {{ doc.current_version?.version_label || 'none yet' }}
        </span>
        <small>Review {{ doc.next_review_date || '—' }} · Owner {{ doc.owner_name }}</small>
        <motion.button
          v-if="doc.has_file"
          class="ghost"
          :whileTap="{ scale: 0.98 }"
          @click="api.download(doc.document_ref)"
        >Download original</motion.button>
      </div>
    </div>

    <div class="layout">
      <div>
        <div class="find glass-strong">
          <input v-model="find" placeholder="Find in this document…" />
        </div>
        <p v-if="sourcePage" class="locate">
          Source page {{ sourcePage }}{{ doc.original_filename ? ` in ${doc.original_filename}` : '' }}
        </p>
        <article class="body glass" v-html="bodyHtml" />
      </div>
      <aside>
        <section class="glass-strong pane">
          <h2>Governance</h2>
          <p>Latest working version {{ versionLabel }} · {{ doc.latest_version?.lifecycle_state }}</p>
          <p v-if="doc.latest_version?.processing_status" class="proc">
            Index {{ doc.latest_version.processing_status.replace('_', ' ') }}
            <span v-if="doc.original_filename"> · {{ doc.original_filename }}</span>
          </p>
          <p v-if="doc.latest_version?.processing_error" class="proc">{{ doc.latest_version.processing_error }}</p>
          <motion.button
            v-if="scanPending && doc.latest_version?.processing_status === 'ocr_unavailable'"
            class="ghost"
            :disabled="!!busy"
            :whileHover="{ y: -1 }"
            @click="run('retry', () => api.retryProcessing(doc.document_ref, versionLabel))"
          >Retry indexing</motion.button>
          <label v-if="canSubmit" class="file">
            Attach a file (PowerPoint, Excel, PDF, Word, or any other file)
            <input type="file" @change="onFile" />
          </label>
          <ol v-if="doc.workflow?.stages?.length" class="steps">
            <li v-for="s in doc.workflow.stages" :key="s.id" :class="s.status">
              <b>{{ s.name }}</b>
              <span>{{ s.status.replace('_', ' ') }}{{ s.assigned_to ? ` · ${s.assigned_to}` : '' }}</span>
            </li>
          </ol>
          <div v-if="doc.workflow?.evidence?.length" class="evidence">
            <h3>Approval evidence</h3>
            <p v-for="(e, i) in doc.workflow.evidence" :key="i">
              <b>{{ e.actor_name }}</b> {{ e.action }}
              <small>{{ e.comment }}</small>
            </p>
          </div>
          <textarea v-if="canSubmit" v-model="change" placeholder="Change description" />
          <textarea v-else-if="acting" v-model="comment" placeholder="Comment required to reject" />
          <div class="actions">
            <motion.button
              v-if="canSubmit"
              class="cta"
              :disabled="!!busy"
              :whileHover="{ y: -1 }"
              :whileTap="{ scale: 0.98 }"
              @click="run('submit', () => api.submit(doc!.document_ref, versionLabel, change || 'Submitted for review'))"
            >{{ busy === 'submit' ? 'Submitting…' : 'Submit for review' }}</motion.button>
            <motion.button
              v-if="acting"
              class="cta"
              :disabled="!!busy"
              @click="run('approve', () => api.approve(acting!.id, comment))"
            >{{ busy === 'approve' ? 'Recording…' : 'Approve' }}</motion.button>
            <motion.button
              v-if="acting"
              class="ghost"
              :disabled="!!busy"
              @click="run('reject', () => api.reject(acting!.id, comment || 'Please revise'))"
            >Request revision</motion.button>
            <motion.button
              v-if="canPublish"
              class="cta"
              :disabled="!!busy"
              @click="run('publish', () => api.publish(doc!.document_ref, versionLabel))"
            >{{ busy === 'publish' ? 'Publishing…' : 'Publish as effective' }}</motion.button>
            <motion.button
              v-if="doc.has_file && (canSubmit || auth.canManageOrg)"
              class="ghost"
              :disabled="!!busy"
              @click="run('file', () => api.removeFile(doc!.document_ref, versionLabel))"
            >Remove uploaded file</motion.button>
            <motion.button
              v-if="canSubmit || auth.canManageOrg"
              class="ghost"
              :disabled="!!busy"
              @click="removeDoc"
            >{{ busy === 'delete' ? 'Removing…' : 'Remove this document' }}</motion.button>
          </div>
          <p v-if="error" class="err">{{ error }}</p>
        </section>
        <section class="glass-strong pane">
          <h2>Related knowledge</h2>
          <p class="proc">Official links first. Similar is inferred, not approved.</p>
          <div v-for="item in linked" :key="'l' + item.id" class="rel">
            <button type="button" class="rel__meta" @click="router.push(`/documents/${item.document_ref}`)">
              <em>{{ item.label }}</em>
              <b>{{ item.title }}</b>
              <small>{{ item.document_ref }} · {{ item.department }}</small>
            </button>
            <button
              v-if="auth.canRelate && item.id"
              type="button"
              class="unlink"
              @click="unlink(item)"
            >Remove</button>
          </div>
          <p v-if="!linked.length" class="proc">No official links yet.</p>
          <h3 v-if="similar.length">Similar</h3>
          <button
            v-for="item in similar"
            :key="item.document_ref"
            type="button"
            class="rel similar"
            @click="router.push(`/documents/${item.document_ref}`)"
          >
            <span class="rel__meta">
              <em>Similar</em>
              <b>{{ item.title }}</b>
              <small>{{ item.document_ref }}{{ item.score ? ` · ${item.score}` : '' }}</small>
            </span>
          </button>
          <form v-if="auth.canRelate" class="relate" @submit.prevent="addLink">
            <select v-model="relType">
              <option v-for="t in relTypes" :key="t.code" :value="t.code">{{ t.name }}</option>
            </select>
            <input v-model="relTo" placeholder="Document id — e.g. AGH-PHARM-FRM-001" />
            <motion.button class="ghost" :disabled="!!busy" :whileHover="{ y: -1 }">
              {{ busy === 'relate' ? 'Linking…' : 'Add link' }}
            </motion.button>
          </form>
        </section>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.page { padding: 8px 8px 32px; }
.pad { padding: 24px; color: var(--muted); }
.back { color: var(--teal); font-weight: 600; margin-bottom: 10px; }
.sample {
  background: rgba(251, 191, 36, 0.18);
  border-radius: 999px;
  padding: 6px 12px;
  display: inline-block;
  font-size: 0.78rem;
  margin: 0 0 12px;
}
.banner {
  border-radius: 28px;
  padding: 22px;
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}
.ref { color: var(--teal); font-weight: 700; letter-spacing: 0.04em; }
h1 { margin: 4px 0; font-family: var(--font-display); letter-spacing: -0.03em; color: var(--ink); }
.banner p { margin: 0; color: var(--muted); }
.authority { text-align: right; display: flex; flex-direction: column; gap: 6px; align-items: flex-end; }
.find {
  border-radius: 999px;
  padding: 4px 14px;
  margin-bottom: 10px;
}
.find input {
  width: 100%;
  border: 0;
  background: transparent;
  color: var(--text);
  outline: none;
  padding: 8px 0;
}
.locate { margin: 0 0 10px; color: var(--teal); font-size: 0.8rem; font-weight: 600; }
.rel {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
  text-align: left;
  border-radius: 14px;
  padding: 10px;
  background: var(--surface-soft);
  color: var(--text);
}
.rel.similar { opacity: 0.92; }
.rel__meta { display: flex; flex-direction: column; gap: 2px; min-width: 0; color: inherit; text-align: left; }
.rel em { font-style: normal; color: var(--teal); font-size: 0.7rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; }
.rel b { font-size: 0.85rem; }
.rel small { color: var(--muted); font-size: 0.75rem; }
.unlink { color: #c2410c; font-size: 0.75rem; font-weight: 650; }
.relate { display: flex; flex-direction: column; gap: 8px; }
.relate select, .relate input {
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 12px;
  padding: 8px 10px;
}
.body :deep(mark) {
  background: rgba(94, 234, 212, 0.45);
  color: inherit;
  border-radius: 3px;
}
.proc { margin: 0; font-size: 0.8rem; color: var(--muted); }
.file {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 0.82rem;
  color: var(--muted);
}
.file input { font-size: 0.8rem; }
.layout { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(280px, 0.8fr); gap: 14px; }
aside { display: flex; flex-direction: column; gap: 14px; }
.body {
  border-radius: 24px;
  padding: 24px 26px 40px;
  color: var(--text);
}
.body :deep(h1), .body :deep(h2), .body :deep(h3) {
  font-family: var(--font-display);
  letter-spacing: -0.03em;
  color: var(--ink);
}
.body :deep(blockquote) {
  margin: 0 0 12px;
  padding: 10px 14px;
  border-radius: 14px;
  background: rgba(251, 191, 36, 0.15);
}
.body :deep(table) { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
.body :deep(td), .body :deep(th) { border-bottom: 1px solid var(--line); padding: 6px 8px; text-align: left; }
.pane { border-radius: 24px; padding: 18px; display: flex; flex-direction: column; gap: 10px; }
h2 { margin: 0; font-family: var(--font-display); font-size: 1rem; }
.steps { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 8px; }
.steps li { display: flex; flex-direction: column; font-size: 0.85rem; padding-left: 12px; border-left: 2px solid var(--line); }
.steps li.approved { border-color: var(--teal); }
.steps li.pending { border-color: #c2410c; }
.evidence p { margin: 0 0 8px; font-size: 0.82rem; }
textarea {
  border: 1px solid var(--line);
  background: var(--surface-soft);
  border-radius: 14px;
  padding: 10px;
  color: var(--text);
  min-height: 72px;
}
.actions { display: flex; flex-direction: column; gap: 8px; }
.cta, .ghost {
  border-radius: 999px;
  padding: 10px 14px;
  font-weight: 600;
}
.cta { background: var(--cta-bg); color: var(--cta-fg); }
.ghost { border: 1px solid var(--line); }
.err { color: #dc2626; font-size: 0.85rem; }
@media (max-width: 900px) {
  .layout, .banner { grid-template-columns: 1fr; display: grid; }
  .authority { text-align: left; }
}
</style>
