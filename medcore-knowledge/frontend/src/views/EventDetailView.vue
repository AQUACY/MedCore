<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { motion } from 'motion-v'
import { api, type ClinicalUnit, type EventAsset, type EventDetail } from '../lib/api'
import AskComposer from '../components/AskComposer.vue'
import { useAuth } from '../stores/auth'

const props = defineProps<{ eventId: string }>()
const router = useRouter()
const auth = useAuth()
const event = ref<EventDetail | null>(null)
const catalog = ref<ClinicalUnit[]>([])
const error = ref('')
const busy = ref('')
const headcount = ref(0)
const notes = ref('')
const addUnitId = ref<number | null>(null)

const presentations = computed(() => event.value?.assets.filter((a) => a.kind === 'presentation') || [])
const minutes = computed(() => event.value?.assets.filter((a) => a.kind === 'minutes') || [])
const other = computed(() => event.value?.assets.filter((a) => a.kind === 'attendance' || a.kind === 'other') || [])
const availableToAdd = computed(() => {
  const invited = new Set(event.value?.units.map((u) => u.id) || [])
  return catalog.value.filter((u) => !invited.has(u.id))
})

function assetsFor(unitId: number) {
  return presentations.value.filter((a) => a.unit_id === unitId)
}

async function load() {
  error.value = ''
  try {
    const [detail, units] = await Promise.all([api.event(props.eventId), api.clinicalUnits()])
    event.value = detail
    catalog.value = units
    headcount.value = detail.attendee_count || 0
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Not found'
  }
}

onMounted(load)
watch(() => props.eventId, load)

async function upload(kind: string, unitId: number | null, file: File | null, title?: string) {
  if (!event.value) return
  busy.value = kind + String(unitId || '')
  error.value = ''
  try {
    event.value = await api.uploadEventAsset(event.value.id, file, {
      kind,
      title: title || file?.name || kind,
      unit_id: unitId,
      notes: notes.value || undefined,
    })
    notes.value = ''
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Upload failed'
  } finally {
    busy.value = ''
  }
}

function onUnitFile(unitId: number, ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) upload('presentation', unitId, file)
  input.value = ''
}

function onKindFile(kind: string, ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) upload(kind, null, file)
  input.value = ''
}

async function saveHeadcount() {
  if (!event.value) return
  busy.value = 'attend'
  try {
    event.value = await api.updateEvent(event.value.id, { attendee_count: Number(headcount.value) || 0 })
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not save attendance'
  } finally {
    busy.value = ''
  }
}

function download(asset: EventAsset) {
  if (!event.value) return
  api.downloadEventAsset(event.value.id, asset.id, asset.original_filename || asset.title)
}

async function includeUnit() {
  if (!event.value || !addUnitId.value) return
  busy.value = 'include'
  try {
    const ids = [...event.value.units.map((u) => u.id), addUnitId.value]
    event.value = await api.updateEvent(event.value.id, { unit_ids: ids })
    addUnitId.value = null
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not add unit'
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div v-if="error && !event" class="pad">{{ error }}</div>
  <div v-else-if="event" class="page k-scroll">
    <button class="back" type="button" @click="router.push('/events')">← Events</button>
    <div class="banner glass-strong">
      <div>
        <p class="eyebrow">{{ event.kind.replace('_', ' ') }}</p>
        <h1>{{ event.title }}</h1>
        <p>{{ event.scheduled_on || 'Date TBC' }} · {{ event.venue || 'Venue TBC' }} · Chair {{ event.chair_name || '—' }}</p>
      </div>
      <div class="stats">
        <b>{{ event.presentation_count }}</b><span>Presentations</span>
        <b>{{ event.attendee_count }}</b><span>Present</span>
        <b>{{ event.unit_count }}</b><span>Units</span>
      </div>
    </div>

    <div class="layout">
      <div class="col">
        <section class="glass-strong pane">
          <h2>Unit presentations</h2>
          <p class="hint">Each ward or unit uploads their slides. PowerPoint, Excel, PDF, or any other file.</p>
          <p v-if="!event.units.length" class="hint">No units on this meeting yet.</p>
          <div v-for="unit in event.units" :key="unit.id" class="unit">
            <div class="unit__h">
              <b>{{ unit.name }}</b>
              <span>{{ assetsFor(unit.id).length }} file{{ assetsFor(unit.id).length === 1 ? '' : 's' }}</span>
            </div>
            <button
              v-for="asset in assetsFor(unit.id)"
              :key="asset.id"
              class="file-row"
              type="button"
              @click="download(asset)"
            >
              <span>{{ asset.title }}</span>
              <small>{{ asset.submitted_by || 'Submitted' }}</small>
            </button>
            <label class="file">
              {{ busy === 'presentation' + unit.id ? 'Uploading…' : 'Upload presentation' }}
              <input type="file" @change="onUnitFile(unit.id, $event)" />
            </label>
          </div>
          <form v-if="auth.canAuthor && availableToAdd.length" class="include" @submit.prevent="includeUnit">
            <select v-model.number="addUnitId" required>
              <option :value="null">Add a unit to this meeting</option>
              <option v-for="u in availableToAdd" :key="u.id" :value="u.id">{{ u.name }}</option>
            </select>
            <motion.button class="cta" :disabled="busy === 'include'" :whileHover="{ y: -1 }">Add</motion.button>
          </form>
          <p v-else-if="auth.canManageOrg && !catalog.length" class="hint">
            <button type="button" class="back" @click="router.push('/governance')">Create units in Governance</button>
          </p>
        </section>

        <section class="glass-strong pane">
          <h2>Minutes &amp; attendance files</h2>
          <p class="hint">Upload the approved minutes and the signed attendance sheet. Headcount is a number — names are not required.</p>
          <div class="actions-row">
            <label class="file compact">
              Minutes
              <input type="file" @change="onKindFile('minutes', $event)" />
            </label>
            <label class="file compact">
              Attendance sheet
              <input type="file" @change="onKindFile('attendance', $event)" />
            </label>
          </div>
          <button
            v-for="asset in [...minutes, ...other]"
            :key="asset.id"
            class="file-row"
            type="button"
            @click="download(asset)"
          >
            <span>{{ asset.kind }} · {{ asset.title }}</span>
            <small>{{ asset.original_filename }}</small>
          </button>
        </section>
      </div>

      <aside class="col">
        <section class="glass-strong pane">
          <h2>Assistant</h2>
          <p class="hint">Ask for a brief when you need one. Attach a Word or PDF template to shape the output, then download and edit.</p>
          <AskComposer
            lock-event
            compact
            :event-id="event.id"
            :event-title="event.title"
          />
          <button type="button" class="back" @click="router.push({ path: '/', query: { event: String(event.id) } })">
            Ask from Discover
          </button>
        </section>
        <section class="glass-strong pane">
          <h2>Attendance</h2>
          <p class="hint">How many people were present. Keep the signed sheet in the files on the left.</p>
          <form class="attend" @submit.prevent="saveHeadcount">
            <input v-model.number="headcount" type="number" min="0" required placeholder="e.g. 13" />
            <motion.button class="cta" :disabled="busy === 'attend'" :whileHover="{ y: -1 }">
              {{ busy === 'attend' ? 'Saving…' : 'Save count' }}
            </motion.button>
          </form>
        </section>
        <p v-if="error" class="err">{{ error }}</p>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.page { padding: 8px 8px 32px; }
.pad { padding: 24px; color: var(--muted); }
.back { color: var(--teal); font-weight: 600; margin-bottom: 10px; }
.banner {
  border-radius: 28px;
  padding: 22px;
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}
.eyebrow { margin: 0; color: var(--teal); font-weight: 650; text-transform: uppercase; font-size: 0.72rem; letter-spacing: 0.04em; }
h1 { margin: 4px 0; font-family: var(--font-display); letter-spacing: -0.03em; color: var(--ink); }
.banner p { margin: 0; color: var(--muted); }
.stats { display: grid; grid-template-columns: repeat(3, auto); gap: 4px 16px; align-content: center; text-align: right; }
.stats b { font-family: var(--font-display); font-size: 1.6rem; color: var(--ink); }
.stats span { color: var(--muted); font-size: 0.75rem; }
.layout { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(280px, 0.8fr); gap: 14px; }
.col { display: flex; flex-direction: column; gap: 14px; }
.pane { border-radius: 24px; padding: 18px; display: flex; flex-direction: column; gap: 10px; }
h2 { margin: 0; font-family: var(--font-display); font-size: 1rem; color: var(--ink); }
.hint { margin: 0; color: var(--muted); font-size: 0.82rem; }
.unit { padding: 10px 0; border-bottom: 1px solid var(--line); }
.unit__h { display: flex; justify-content: space-between; font-size: 0.85rem; }
.unit__h span { color: var(--muted); }
.file-row {
  width: 100%;
  display: flex;
  justify-content: space-between;
  gap: 8px;
  text-align: left;
  padding: 8px 0;
  color: var(--text);
}
.file-row small { color: var(--muted); }
.file { display: flex; flex-direction: column; gap: 6px; font-size: 0.8rem; color: var(--muted); margin-top: 6px; }
.file.compact { margin: 0; }
.include {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 8px;
  margin-top: 8px;
}
.include select {
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 12px;
  padding: 8px 10px;
}
.include .cta { grid-column: auto; }
.actions-row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.brief :deep(h1), .brief :deep(h2), .brief :deep(h3) {
  font-family: var(--font-display);
  letter-spacing: -0.03em;
  color: var(--ink);
}
.brief :deep(p), .brief :deep(li) { font-size: 0.88rem; color: var(--text); }
.attend { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.attend input, .attend select {
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 12px;
  padding: 8px 10px;
}
.cta {
  grid-column: 1 / -1;
  border-radius: 999px;
  padding: 8px 14px;
  background: var(--cta-bg);
  color: var(--cta-fg);
  font-weight: 600;
}
.people { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.people li { display: flex; flex-direction: column; font-size: 0.85rem; }
.people span { color: var(--muted); font-size: 0.75rem; }
.err { color: #dc2626; font-size: 0.85rem; }
@media (max-width: 900px) {
  .layout, .banner, .attend { grid-template-columns: 1fr; display: grid; }
  .stats { text-align: left; grid-template-columns: repeat(3, 1fr); }
}
</style>
