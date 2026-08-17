<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { motion } from 'motion-v'
import { api, type ClinicalUnit, type EventListItem } from '../lib/api'
import { useAuth } from '../stores/auth'

const auth = useAuth()
const router = useRouter()
const items = ref<EventListItem[]>([])
const units = ref<ClinicalUnit[]>([])
const loading = ref(false)
const error = ref('')
const creating = ref(false)
const busy = ref(false)
const title = ref('')
const kind = ref('morbidity')
const scheduledOn = ref('')
const venue = ref('Clinical Conference Room')
const chair = ref('')
const selected = ref<number[]>([])

const kinds = ref<{ id: number; code: string; name: string }[]>([])

async function load() {
  loading.value = true
  error.value = ''
  try {
    units.value = await api.clinicalUnits()
    items.value = await api.events()
    kinds.value = await api.eventKinds()
    if (kinds.value.length && !kinds.value.some((k) => k.code === kind.value)) kind.value = kinds.value[0].code
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not load events'
  } finally {
    loading.value = false
  }
}

onMounted(load)

function toggleUnit(id: number) {
  if (selected.value.includes(id)) selected.value = selected.value.filter((x) => x !== id)
  else selected.value = [...selected.value, id]
}

function allUnits() {
  selected.value = units.value.map((u) => u.id)
}

async function create() {
  busy.value = true
  error.value = ''
  try {
    const created = await api.createEvent({
      title: title.value,
      kind: kind.value,
      scheduled_on: scheduledOn.value || null,
      venue: venue.value || null,
      chair_name: chair.value || null,
      unit_ids: selected.value,
    })
    creating.value = false
    title.value = ''
    await router.push(`/events/${created.id}`)
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not create event'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="events k-scroll">
    <header class="hero">
      <div>
        <p class="eyebrow">Clinical meetings</p>
        <h1>Events</h1>
        <p class="lede">
          Create a meeting, collect ward presentations, minutes, and attendance. Ask for a brief when you need one.
        </p>
      </div>
      <motion.button
        v-if="auth.canAuthor"
        class="cta"
        :whileHover="{ y: -1 }"
        :whilePress="{ scale: 0.98 }"
        @click="creating = !creating; allUnits()"
      >{{ creating ? 'Cancel' : 'New event' }}</motion.button>
    </header>
    <p v-if="auth.canManageOrg" class="manage">
      <button type="button" class="link" @click="router.push('/governance')">Manage units</button>
    </p>

    <form v-if="creating" class="glass-strong form" @submit.prevent="create">
      <label>Title <input v-model="title" required minlength="3" placeholder="Q3 Morbidity &amp; Mortality Meeting" /></label>
      <div class="row">
        <label>Kind
          <select v-model="kind">
            <option v-for="k in kinds" :key="k.code" :value="k.code">{{ k.name }}</option>
          </select>
        </label>
        <label>Date <input v-model="scheduledOn" type="date" /></label>
      </div>
      <div class="row">
        <label>Venue <input v-model="venue" /></label>
        <label>Chair <input v-model="chair" placeholder="Clinical Care" /></label>
      </div>
      <div>
        <div class="units-h">
          <span>Units to present</span>
          <button v-if="units.length" type="button" class="link" @click="allUnits">Select all</button>
        </div>
        <p v-if="!units.length" class="muted">
          No units yet.
          <button v-if="auth.canManageOrg" type="button" class="link" @click="router.push('/governance')">Add them in Governance</button>
          <span v-else>Ask an administrator to add wards and units first.</span>
        </p>
        <div class="chips">
          <button
            v-for="u in units"
            :key="u.id"
            type="button"
            class="k-chip"
            :class="{ 'is-on': selected.includes(u.id) }"
            @click="toggleUnit(u.id)"
          >{{ u.name }}</button>
        </div>
      </div>
      <p v-if="error" class="err">{{ error }}</p>
      <motion.button class="cta" :disabled="busy" :whileHover="{ y: -1 }">{{ busy ? 'Creating…' : 'Create event' }}</motion.button>
    </form>

    <p v-if="loading" class="muted">Loading events…</p>
    <p v-else-if="!items.length && !creating" class="muted">No events yet. Clinical care can create the first meeting.</p>
    <div class="grid">
      <motion.button
        v-for="item in items"
        :key="item.id"
        class="card glass-strong"
        :whileHover="{ y: -2 }"
        :whilePress="{ scale: 0.99 }"
        @click="router.push(`/events/${item.id}`)"
      >
        <span class="k-status" :class="item.status">{{ item.status }}</span>
        <h2>{{ item.title }}</h2>
        <p>{{ item.kind.replace('_', ' ') }} · {{ item.scheduled_on || 'Date TBC' }} · {{ item.venue || 'Venue TBC' }}</p>
        <div class="meta">
          <span>{{ item.unit_count }} units</span>
          <span>{{ item.presentation_count }} presentations</span>
          <span>{{ item.attendee_count }} present</span>
        </div>
      </motion.button>
    </div>
  </div>
</template>

<style scoped>
.events { padding: 8px 8px 32px; }
.hero { display: flex; justify-content: space-between; gap: 16px; align-items: flex-end; margin-bottom: 18px; }
.eyebrow { margin: 0; color: var(--teal); font-weight: 650; letter-spacing: 0.04em; text-transform: uppercase; font-size: 0.72rem; }
h1 { margin: 4px 0 0; font-family: var(--font-display); letter-spacing: -0.04em; color: var(--ink); }
.lede { color: var(--muted); max-width: 52ch; }
.form { border-radius: 28px; padding: 22px; display: flex; flex-direction: column; gap: 12px; margin-bottom: 18px; }
label { display: flex; flex-direction: column; gap: 6px; font-size: 0.85rem; color: var(--muted); font-weight: 550; }
input, select {
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 14px;
  padding: 10px 12px;
}
.row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.units-h { display: flex; justify-content: space-between; font-size: 0.82rem; color: var(--muted); margin-bottom: 8px; }
.link { color: var(--teal); font-weight: 600; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.cta {
  align-self: flex-start;
  border-radius: 999px;
  padding: 10px 18px;
  background: var(--cta-bg);
  color: var(--cta-fg);
  font-weight: 600;
}
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px; }
.card {
  text-align: left;
  border-radius: 24px;
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.card h2 { margin: 0; font-family: var(--font-display); font-size: 1.1rem; color: var(--ink); letter-spacing: -0.03em; }
.card p { margin: 0; color: var(--muted); font-size: 0.82rem; }
.meta { display: flex; gap: 12px; font-size: 0.78rem; color: var(--teal); font-weight: 600; margin-top: 8px; }
.muted { color: var(--muted); }
.manage { margin: -8px 0 16px; }
.err { color: #dc2626; font-size: 0.85rem; }
.k-status { align-self: flex-start; font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.04em; }
@media (max-width: 720px) { .hero, .row { grid-template-columns: 1fr; display: grid; } }
</style>
