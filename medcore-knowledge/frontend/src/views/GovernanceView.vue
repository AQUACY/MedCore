<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { motion } from 'motion-v'
import { api, type ClinicalUnit, type DocumentListItem, type Notice } from '../lib/api'
import { useAuth } from '../stores/auth'

const router = useRouter()
const auth = useAuth()
const dash = ref<Awaited<ReturnType<typeof api.reviews>> | null>(null)
const notices = ref<Notice[]>([])
const units = ref<ClinicalUnit[]>([])
const depts = ref<{ id: number; code: string; name: string }[]>([])
const name = ref('')
const code = ref('')
const departmentId = ref<number | null>(null)
const editing = ref<number | null>(null)
const error = ref('')
const busy = ref('')
const deptName = ref('')
const deptCode = ref('')
const editingDept = ref<number | null>(null)
const people = ref<{ id: number; username: string; email: string; full_name: string; department_id: number | null; is_active: boolean; roles: { code: string; name: string }[] }[]>([])
const roles = ref<{ code: string; name: string }[]>([])
const personName = ref('')
const personUser = ref('')
const personEmail = ref('')
const personPass = ref('')
const personDept = ref<number | null>(null)
const personRole = ref('reader')
const editingUser = ref<number | null>(null)
const ollamaUrl = ref('')
const ollamaModel = ref('')
const brainModels = ref<string[]>([])
const brainOnline = ref(false)
const brainWarm = ref(false)
const brainNote = ref('')
const eventKindName = ref('')
const eventKinds = ref<{ id: number; code: string; name: string }[]>([])
const uploads = ref<DocumentListItem[]>([])

async function loadUnits() {
  if (!auth.canManageOrg) return
  units.value = await api.adminUnits()
  depts.value = await api.departments(true)
}

async function loadAdmin() {
  if (auth.canManageOrg) {
    depts.value = await api.departments(true)
    eventKinds.value = await api.eventKinds()
    try {
      const brain = await api.brain()
      ollamaUrl.value = brain.base_url || ''
      ollamaModel.value = brain.model
      brainModels.value = brain.models || []
      brainOnline.value = !!brain.online
      brainWarm.value = !!brain.warm
    } catch {
      brainOnline.value = false
    }
    try {
      uploads.value = await api.documents({ status: 'any' })
    } catch {
      uploads.value = []
    }
  }
  if (auth.canManageUsers) {
    people.value = await api.users()
    roles.value = await api.roles()
  }
}

onMounted(async () => {
  dash.value = await api.reviews()
  try {
    notices.value = await api.notices()
  } catch {
    notices.value = []
  }
  await loadUnits()
  await loadAdmin()
})

async function openNotice(item: Notice) {
  if (!item.read) {
    try {
      await api.markNoticeRead(item.id)
      item.read = true
    } catch {
      /* still open */
    }
  }
  if (item.document_ref) router.push(`/documents/${item.document_ref}`)
}

async function saveUnit() {
  if (!name.value.trim()) return
  busy.value = 'save'
  error.value = ''
  try {
    const body = {
      name: name.value.trim(),
      code: code.value.trim() || undefined,
      department_id: departmentId.value || null,
    }
    if (editing.value) await api.updateUnit(editing.value, body)
    else await api.createUnit(body)
    name.value = ''
    code.value = ''
    departmentId.value = null
    editing.value = null
    await loadUnits()
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not save unit'
  } finally {
    busy.value = ''
  }
}

function edit(unit: ClinicalUnit) {
  editing.value = unit.id
  name.value = unit.name
  code.value = unit.code
  departmentId.value = unit.department_id
}

function cancelEdit() {
  editing.value = null
  name.value = ''
  code.value = ''
  departmentId.value = null
}

async function remove(unit: ClinicalUnit) {
  if (!confirm(`Remove ${unit.name}? It will leave existing event files, but will no longer appear on new meetings.`)) return
  busy.value = 'del' + unit.id
  error.value = ''
  try {
    await api.deleteUnit(unit.id)
    if (editing.value === unit.id) cancelEdit()
    await loadUnits()
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not delete unit'
  } finally {
    busy.value = ''
  }
}

async function saveDept() {
  if (!deptName.value.trim()) return
  busy.value = 'dept'
  try {
    const body = { name: deptName.value.trim(), code: deptCode.value.trim() || undefined }
    if (editingDept.value) await api.updateDepartment(editingDept.value, body)
    else await api.createDepartment(body)
    deptName.value = ''
    deptCode.value = ''
    editingDept.value = null
    await loadAdmin()
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not save department'
  } finally {
    busy.value = ''
  }
}

async function savePerson() {
  busy.value = 'user'
  try {
    const body: Record<string, unknown> = {
      full_name: personName.value.trim(),
      department_id: personDept.value,
      role_codes: [personRole.value],
    }
    if (editingUser.value) {
      if (personPass.value) body.password = personPass.value
      await api.updateUser(editingUser.value, body)
    } else {
      await api.createUser({
        ...body,
        username: personUser.value.trim(),
        email: personEmail.value.trim(),
        password: personPass.value,
      })
    }
    personName.value = personUser.value = personEmail.value = personPass.value = ''
    editingUser.value = null
    await loadAdmin()
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not save user'
  } finally {
    busy.value = ''
  }
}

function editPerson(row: (typeof people.value)[0]) {
  editingUser.value = row.id
  personName.value = row.full_name
  personUser.value = row.username
  personEmail.value = row.email
  personDept.value = row.department_id
  personRole.value = row.roles[0]?.code || 'reader'
}

async function saveBrain() {
  busy.value = 'brain'
  brainNote.value = ''
  try {
    const next = await api.saveBrain({ base_url: ollamaUrl.value, model: ollamaModel.value })
    brainOnline.value = !!next.online
    brainModels.value = next.models || []
    brainNote.value = next.online ? 'Saved. New Ask answers use this model.' : 'Saved, but Ollama is offline.'
  } catch (e: unknown) {
    brainNote.value = e instanceof Error ? e.message : 'Could not save'
  } finally {
    busy.value = ''
  }
}

async function warmBrain() {
  busy.value = 'warm'
  brainNote.value = ''
  try {
    const out = await api.preloadBrain()
    brainWarm.value = out.ok
    brainNote.value = out.ok ? `Warmed ${out.model}` : 'Ollama did not load the model.'
  } catch (e: unknown) {
    brainNote.value = e instanceof Error ? e.message : 'Warm failed'
  } finally {
    busy.value = ''
  }
}

async function saveKind() {
  if (!eventKindName.value.trim()) return
  busy.value = 'kind'
  try {
    await api.createEventKind({ name: eventKindName.value.trim() })
    eventKindName.value = ''
    eventKinds.value = await api.eventKinds()
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not save event kind'
  } finally {
    busy.value = ''
  }
}

async function removeUpload(ref: string) {
  if (!confirm(`Remove ${ref} from the library?`)) return
  await api.deleteDocument(ref)
  uploads.value = uploads.value.filter((item) => item.document_ref !== ref)
}
</script>

<template>
  <div class="gov k-scroll">
    <h1>Governance</h1>
    <p class="lede">Review dates flag the dashboard. They never silently unpublish an effective document.</p>
    <div v-if="dash" class="bento">
      <motion.div class="stat glass-strong" :initial="{ opacity: 0, y: 12 }" :animate="{ opacity: 1, y: 0 }">
        <b>{{ dash.due_in_90 }}</b><span>Due in 90 days</span>
      </motion.div>
      <motion.div class="stat glass-strong" :initial="{ opacity: 0, y: 12 }" :animate="{ opacity: 1, y: 0 }" :transition="{ delay: 0.05 }">
        <b>{{ dash.due_in_30 }}</b><span>Due in 30 days</span>
      </motion.div>
      <motion.div class="stat glass-strong" :initial="{ opacity: 0, y: 12 }" :animate="{ opacity: 1, y: 0 }" :transition="{ delay: 0.1 }">
        <b>{{ dash.due_now }}</b><span>Due now</span>
      </motion.div>
      <motion.div class="stat glass-strong overdue" :initial="{ opacity: 0, y: 12 }" :animate="{ opacity: 1, y: 0 }" :transition="{ delay: 0.15 }">
        <b>{{ dash.overdue }}</b><span>Overdue</span>
      </motion.div>
    </div>
    <section v-if="notices.length" class="glass-strong list">
      <h2>Your review notices</h2>
      <button
        v-for="item in notices"
        :key="item.id"
        class="row"
        :class="{ unread: !item.read }"
        @click="openNotice(item)"
      >
        <div>
          <b>{{ item.title }}</b>
          <span>{{ item.body }}</span>
        </div>
      </button>
    </section>
    <section v-if="dash" class="glass-strong list">
      <h2>Review calendar</h2>
      <button v-for="item in dash.items" :key="item.document_ref" class="row" @click="router.push(`/documents/${item.document_ref}`)">
        <div>
          <b>{{ item.title }}</b>
          <span>{{ item.document_ref }} · {{ item.department }}</span>
        </div>
        <em :class="item.state">{{ item.state }} · {{ item.due_date }}</em>
      </button>
    </section>

    <section v-if="auth.canManageOrg" class="glass-strong units">
      <h2>Clinical units</h2>
      <p class="hint">Wards and units used on events. Add, rename, or remove them here — they are not fixed in the product.</p>
      <form class="add" @submit.prevent="saveUnit">
        <input v-model="name" required placeholder="Name — e.g. Female Ward" />
        <input v-model="code" placeholder="Code (optional)" />
        <select v-model.number="departmentId">
          <option :value="null">Department (optional)</option>
          <option v-for="d in depts" :key="d.id" :value="d.id">{{ d.name }}</option>
        </select>
        <motion.button class="cta" :disabled="busy === 'save'" :whileHover="{ y: -1 }">
          {{ busy === 'save' ? 'Saving…' : editing ? 'Save changes' : 'Add unit' }}
        </motion.button>
        <button v-if="editing" type="button" class="ghost" @click="cancelEdit">Cancel</button>
      </form>
      <p v-if="error" class="err">{{ error }}</p>
      <p v-if="!units.length" class="hint">No units yet. Add A&amp;E, Maternity, NICU, or any other ward your hospital uses.</p>
      <div v-for="unit in units" :key="unit.id" class="unit-row">
        <div>
          <b>{{ unit.name }}</b>
          <span>{{ unit.code }}{{ unit.department_name ? ` · ${unit.department_name}` : '' }}</span>
        </div>
        <div class="acts">
          <button type="button" @click="edit(unit)">Edit</button>
          <button type="button" class="danger" :disabled="busy === 'del' + unit.id" @click="remove(unit)">Delete</button>
        </div>
      </div>
    </section>

    <section v-if="auth.canManageOrg" class="glass-strong units">
      <h2>Departments</h2>
      <p class="hint">These appear when you create a user or a document. Pharmacy staff only see Pharmacy when they file.</p>
      <form class="add slim" @submit.prevent="saveDept">
        <input v-model="deptName" required placeholder="Name — e.g. Radiology" />
        <input v-model="deptCode" placeholder="Code (optional)" />
        <motion.button class="cta" :disabled="busy === 'dept'" :whileHover="{ y: -1 }">
          {{ editingDept ? 'Save department' : 'Add department' }}
        </motion.button>
      </form>
      <div v-for="d in depts" :key="d.id" class="unit-row">
        <div>
          <b>{{ d.name }}</b>
          <span>{{ d.code }}</span>
        </div>
        <div class="acts">
          <button type="button" @click="editingDept = d.id; deptName = d.name; deptCode = d.code">Edit</button>
          <button type="button" class="danger" @click="api.deleteDepartment(d.id).then(loadAdmin)">Remove</button>
        </div>
      </div>
    </section>

    <section v-if="auth.canManageUsers" class="glass-strong units">
      <h2>Users</h2>
      <p class="hint">Assign a department and a role. Readers see hospital-wide files plus their department’s own documents.</p>
      <form class="add people" @submit.prevent="savePerson">
        <input v-model="personName" required placeholder="Full name" />
        <input v-if="!editingUser" v-model="personUser" required placeholder="Username" />
        <input v-if="!editingUser" v-model="personEmail" required type="email" placeholder="Email" />
        <input v-model="personPass" :required="!editingUser" type="password" placeholder="Password" />
        <select v-model.number="personDept">
          <option :value="null">Department</option>
          <option v-for="d in depts" :key="d.id" :value="d.id">{{ d.name }}</option>
        </select>
        <select v-model="personRole">
          <option v-for="r in roles" :key="r.code" :value="r.code">{{ r.name }}</option>
        </select>
        <motion.button class="cta" :disabled="busy === 'user'" :whileHover="{ y: -1 }">
          {{ editingUser ? 'Save user' : 'Add user' }}
        </motion.button>
      </form>
      <div v-for="row in people" :key="row.id" class="unit-row">
        <div>
          <b>{{ row.full_name }}</b>
          <span>{{ row.username }} · {{ row.roles.map((r) => r.name).join(', ') }}</span>
        </div>
        <div class="acts">
          <button type="button" @click="editPerson(row)">Edit</button>
          <button type="button" class="danger" @click="api.updateUser(row.id, { is_active: !row.is_active }).then(loadAdmin)">
            {{ row.is_active ? 'Disable' : 'Enable' }}
          </button>
        </div>
      </div>
    </section>

    <section v-if="auth.canManageOrg" class="glass-strong units">
      <h2>Assistant model</h2>
      <p class="hint">
        Same idea as MedCore AI. On this machine the 3B models time out, so Ask uses qwen2.5:1.5b unless you pick another.
        If the model is offline, Ask still returns the matching paragraphs from the library — it does not invent an answer.
        Warm the model once so the next question is faster.
      </p>
      <p class="hint">Status: {{ brainOnline ? (brainWarm ? 'Online and warm' : 'Online, not loaded yet') : 'Offline' }}</p>
      <form class="add slim" @submit.prevent="saveBrain">
        <input v-model="ollamaUrl" placeholder="Ollama URL" />
        <select v-model="ollamaModel">
          <option v-if="ollamaModel && !brainModels.includes(ollamaModel)" :value="ollamaModel">{{ ollamaModel }}</option>
          <option v-for="m in brainModels" :key="m" :value="m">{{ m }}</option>
        </select>
        <motion.button class="cta" :disabled="busy === 'brain'" :whileHover="{ y: -1 }">Save model</motion.button>
        <button type="button" class="ghost" :disabled="busy === 'warm'" @click="warmBrain">Warm</button>
      </form>
      <p v-if="brainNote" class="hint">{{ brainNote }}</p>
    </section>

    <section v-if="auth.canManageOrg" class="glass-strong units">
      <h2>Event kinds</h2>
      <p class="hint">Morbidity, peer review, and the rest are examples. Add the meetings your hospital actually runs.</p>
      <form class="add slim" @submit.prevent="saveKind">
        <input v-model="eventKindName" required placeholder="Name — e.g. Audit meeting" />
        <motion.button class="cta" :disabled="busy === 'kind'" :whileHover="{ y: -1 }">Add kind</motion.button>
      </form>
      <div v-for="k in eventKinds" :key="k.code" class="unit-row">
        <div><b>{{ k.name }}</b><span>{{ k.code }}</span></div>
        <button v-if="k.id" type="button" class="danger" @click="api.deleteEventKind(k.id).then(() => api.eventKinds().then((rows) => eventKinds = rows))">Remove</button>
      </div>
    </section>

    <section v-if="auth.canManageOrg" class="glass-strong units">
      <h2>Uploaded documents</h2>
      <p class="hint">Remove a draft or an unused file from the library. Effective documents stay until an administrator removes them.</p>
      <div v-for="item in uploads" :key="item.document_ref" class="unit-row">
        <button type="button" class="row" @click="router.push(`/documents/${item.document_ref}`)">
          <div>
            <b>{{ item.title }}</b>
            <span>{{ item.document_ref }} · {{ item.lifecycle_state.replace('_', ' ') }}</span>
          </div>
        </button>
        <button type="button" class="danger" @click="removeUpload(item.document_ref)">Remove</button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.gov { padding: 8px 8px 32px; }
h1 { margin: 0; font-family: var(--font-display); letter-spacing: -0.04em; color: var(--ink); }
.lede { color: var(--muted); }
.bento { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin: 18px 0; }
.stat {
  border-radius: 24px;
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.stat b { font-family: var(--font-display); font-size: 2rem; letter-spacing: -0.04em; color: var(--ink); }
.stat span { color: var(--muted); font-size: 0.82rem; }
.overdue b { color: #c2410c; }
.list, .units { border-radius: 24px; padding: 16px; margin-top: 14px; }
h2 { margin: 0 0 10px; font-family: var(--font-display); font-size: 1rem; }
.row, .unit-row {
  width: 100%;
  display: flex;
  justify-content: space-between;
  gap: 12px;
  text-align: left;
  padding: 12px 8px;
  border-bottom: 1px solid var(--line);
}
.row span, .unit-row span { display: block; color: var(--muted); font-size: 0.78rem; }
em { font-style: normal; font-size: 0.8rem; color: var(--muted); }
em.overdue { color: #c2410c; font-weight: 650; }
.unread { box-shadow: inset 3px 0 0 var(--teal); }
.hint { margin: 0 0 12px; color: var(--muted); font-size: 0.85rem; }
.add {
  display: grid;
  grid-template-columns: 1.4fr 0.7fr 1fr auto auto;
  gap: 8px;
  margin-bottom: 12px;
}
.add.slim { grid-template-columns: 1.4fr 0.8fr auto auto; }
.add.people { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.add input, .add select {
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 12px;
  padding: 8px 10px;
}
.cta {
  border-radius: 999px;
  padding: 8px 14px;
  background: var(--cta-bg);
  color: var(--cta-fg);
  font-weight: 600;
  white-space: nowrap;
}
.ghost, .acts button {
  color: var(--teal);
  font-weight: 600;
  font-size: 0.82rem;
}
.acts { display: flex; gap: 10px; align-items: center; }
.danger { color: #c2410c !important; }
.err { color: #dc2626; font-size: 0.85rem; }
@media (max-width: 800px) {
  .bento { grid-template-columns: 1fr 1fr; }
  .add { grid-template-columns: 1fr; }
}
</style>
