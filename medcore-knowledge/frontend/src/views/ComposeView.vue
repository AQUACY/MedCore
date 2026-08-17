<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { motion } from 'motion-v'
import { api } from '../lib/api'
import { useAuth } from '../stores/auth'

const router = useRouter()
const auth = useAuth()
const title = ref('')
const type = ref('SOP')
const departmentId = ref<number | null>(null)
const classification = ref('internal')
const visibility = ref('hospital')
const reviewMonths = ref(12)
const body = ref('')
const file = ref<File | null>(null)
const types = ref<{ code: string; name: string }[]>([])
const depts = ref<{ id: number; code: string; name: string }[]>([])
const classes = ref<{ code: string; name: string }[]>([])
const error = ref('')
const busy = ref(false)

onMounted(async () => {
  const [t, d, c] = await Promise.all([api.types(), api.departments(), api.classifications()])
  types.value = t
  depts.value = d
  classes.value = c.filter((row) => row.code !== 'public')
  departmentId.value = auth.user?.department_id || d[0]?.id || null
})

async function create() {
  if (!departmentId.value) return
  busy.value = true
  error.value = ''
  try {
    const created = await api.createDocument({
      title: title.value,
      document_type_code: type.value,
      department_id: departmentId.value,
      classification_code: classification.value,
      visibility_scope: visibility.value,
      review_period_months: reviewMonths.value,
      markdown_body: body.value,
    })
    if (file.value) {
      await api.upload(created.document_ref, created.latest_version?.version_label || '1.0', file.value)
    }
    await router.push(`/documents/${created.document_ref}`)
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not create'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="compose k-scroll">
    <h1>New controlled document</h1>
    <p class="lede">This creates a draft. It is not policy until it is approved and effective.</p>
    <form class="glass-strong form" @submit.prevent="create">
      <label>Title <input v-model="title" required minlength="3" /></label>
      <div class="row">
        <label>Type
          <select v-model="type">
            <option v-for="t in types" :key="t.code" :value="t.code">{{ t.code }} — {{ t.name }}</option>
          </select>
        </label>
        <label>Department
          <select v-model.number="departmentId">
            <option v-for="d in depts" :key="d.id" :value="d.id">{{ d.code }} — {{ d.name }}</option>
          </select>
        </label>
      </div>
      <div class="row">
        <label>Who may see it
          <select v-model="classification">
            <option value="internal">Internal — logged-in staff</option>
            <option value="restricted">Restricted — this department</option>
            <option value="confidential">Confidential — department heads and admins</option>
          </select>
        </label>
        <label>Audience
          <select v-model="visibility">
            <option value="hospital">Whole hospital</option>
            <option value="department">This department only</option>
          </select>
        </label>
      </div>
      <label>Review every (months)
        <input v-model.number="reviewMonths" type="number" min="1" max="60" />
      </label>
      <p class="hint">
        Confidential HR policies use Confidential + this department only — the same pattern as the seeded Staff Disciplinary Policy.
        Department staff see hospital-wide internal documents plus their own department’s files.
      </p>
      <label>Body (markdown)
        <textarea v-model="body" placeholder="# Title&#10;&#10;## 1. Purpose" />
      </label>
      <label>Original file (optional — any type)
        <input type="file" @change="file = ($event.target as HTMLInputElement).files?.[0] || null" />
      </label>
      <p v-if="error" class="err">{{ error }}</p>
      <motion.button class="cta" :disabled="busy" :whileHover="{ y: -1 }">{{ busy ? 'Creating…' : 'Save draft' }}</motion.button>
    </form>
  </div>
</template>

<style scoped>
.compose { padding: 8px 8px 32px; max-width: 720px; }
h1 { margin: 0; font-family: var(--font-display); letter-spacing: -0.04em; color: var(--ink); }
.lede, .hint { color: var(--muted); }
.hint { margin: 0; font-size: 0.8rem; }
.form {
  margin-top: 16px;
  border-radius: 28px;
  padding: 22px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
label { display: flex; flex-direction: column; gap: 6px; font-size: 0.85rem; color: var(--muted); font-weight: 550; }
input, select, textarea {
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 14px;
  padding: 10px 12px;
}
textarea { min-height: 220px; font-family: inherit; }
.row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.cta {
  align-self: flex-start;
  border-radius: 999px;
  padding: 10px 18px;
  background: var(--cta-bg);
  color: var(--cta-fg);
  font-weight: 600;
}
.err { color: #dc2626; }
@media (max-width: 720px) { .row { grid-template-columns: 1fr; } }
</style>
