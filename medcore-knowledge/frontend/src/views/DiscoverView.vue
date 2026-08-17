<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { motion } from 'motion-v'
import { api, type DocumentListItem } from '../lib/api'
import { useAuth } from '../stores/auth'
import AskComposer from '../components/AskComposer.vue'
import DocumentCard from '../components/DocumentCard.vue'
import SealMark from '../components/SealMark.vue'

const auth = useAuth()
const route = useRoute()
const router = useRouter()
const q = ref('')
const type = ref('')
const departmentId = ref<number | null>(null)
const items = ref<DocumentListItem[]>([])
const depts = ref<{ id: number; code: string; name: string }[]>([])
const loading = ref(false)
const types = ['', 'SOP', 'POL', 'GL', 'FRM', 'PROC']
const semanticOff = ref(false)
const taggedEventId = ref<number | null>(null)

async function load() {
  loading.value = true
  try {
    const result = await api.search({
      q: q.value,
      filters: {
        status: 'effective',
        type: type.value || undefined,
        department_id: departmentId.value || undefined,
      },
    })
    semanticOff.value = !result.semantic_available
    items.value = result.items.map((hit) => ({
      document_ref: hit.document_id,
      title: hit.title,
      document_type: hit.document_type,
      department: hit.department,
      classification: hit.classification,
      lifecycle_state: hit.status,
      version: hit.version,
      effective_date: hit.effective_date,
      next_review_date: hit.next_review_date,
      owner_name: hit.owner_name,
      snippet: hit.snippet,
      file: hit.source?.file || null,
      page: hit.source?.page ?? null,
      section: hit.source?.section || null,
    }))
  } catch {
    items.value = []
  } finally {
    loading.value = false
  }
}

function syncTaggedEvent() {
  const raw = route.query.event
  const id = Number(Array.isArray(raw) ? raw[0] : raw)
  taggedEventId.value = Number.isFinite(id) && id > 0 ? id : null
}

onMounted(async () => {
  syncTaggedEvent()
  depts.value = await api.departments()
  await load()
})
watch([type, departmentId], load)
watch(() => route.query.event, syncTaggedEvent)

function search() {
  load()
}

function openHit(item: DocumentListItem) {
  const query: Record<string, string> = {}
  if (q.value.trim()) {
    if (item.page) query.page = String(item.page)
    const locate = item.section || item.snippet?.slice(0, 80)
    if (locate) query.q = locate
  }
  router.push({ path: `/documents/${item.document_ref}`, query })
}
</script>

<template>
  <div class="discover k-scroll">
    <header class="hero">
      <div>
        <p class="eyebrow">Institutional knowledge</p>
        <h1>Hello, {{ auth.firstName }}. What is official today?</h1>
        <p class="lede">Search approved policies, or ask the assistant — tag a meeting when you want a brief.</p>
        <AskComposer
          v-model:question="q"
          show-search
          :event-id="taggedEventId"
          @search="search"
        />
        <div class="chips">
          <button v-for="t in types" :key="t || 'all'" class="k-chip" :class="{ 'is-on': type === t }" @click="type = t">
            {{ t || 'All' }}
          </button>
        </div>
      </div>
      <SealMark />
    </header>

    <section class="collections">
      <div class="section-h">
        <h2>Departments</h2>
        <span>Filter by the owning unit — not a folder tree</span>
      </div>
      <div class="dept-row">
        <motion.button
          class="dept glass-strong"
          :class="{ 'is-on': departmentId === null }"
          :whileHover="{ y: -2 }"
          :whileTap="{ scale: 0.98 }"
          @click="departmentId = null"
        >
          <b>All units</b>
          <span>Hospital-wide</span>
        </motion.button>
        <motion.button
          v-for="(d, i) in depts"
          :key="d.id"
          class="dept glass-strong"
          :class="{ 'is-on': departmentId === d.id }"
          :initial="{ opacity: 0, transform: 'translateY(8px)' }"
          :animate="{ opacity: 1, transform: 'translateY(0px)' }"
          :transition="{ delay: i * 0.04, type: 'spring', visualDuration: 0.35, bounce: 0.05 }"
          :whileHover="{ y: -2 }"
          :whileTap="{ scale: 0.98 }"
          @click="departmentId = d.id"
        >
          <b>{{ d.name }}</b>
          <span>{{ d.code }}</span>
        </motion.button>
      </div>
    </section>

    <section>
      <div class="section-h">
        <h2>Current effective documents</h2>
        <span>{{ items.length }} visible to you{{ semanticOff ? ' · keyword only' : ' · hybrid search' }}</span>
      </div>
      <div v-if="loading" class="muted">Looking through the library…</div>
      <div v-else class="grid">
        <DocumentCard
          v-for="(item, i) in items"
          :key="item.document_ref"
          :item="item"
          :index="i"
          @click="openHit(item)"
        />
      </div>
    </section>
  </div>
</template>

<style scoped>
.discover { padding: 8px 8px 24px; }
.hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 240px;
  gap: 12px;
  align-items: start;
  margin-bottom: 22px;
}
.eyebrow {
  margin: 0 0 6px;
  color: var(--teal);
  font-weight: 650;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  font-size: 0.75rem;
}
h1 {
  margin: 0 0 8px;
  font-family: var(--font-display);
  font-size: clamp(1.6rem, 3vw, 2.2rem);
  letter-spacing: -0.04em;
  color: var(--ink);
}
.lede { margin: 0 0 16px; color: var(--muted); }
.chips { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 14px; }
.section-h {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 14px;
}
h2 { margin: 0; font-family: var(--font-display); font-size: 1.1rem; letter-spacing: -0.03em; }
.section-h span { color: var(--muted); font-size: 0.82rem; }
.dept-row {
  display: flex;
  gap: 10px;
  overflow-x: auto;
  padding-bottom: 8px;
  margin-bottom: 22px;
}
.dept {
  flex: 0 0 auto;
  min-width: 148px;
  border-radius: 22px;
  padding: 14px 16px;
  text-align: left;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.dept b { color: var(--ink); font-family: var(--font-display); letter-spacing: -0.03em; }
.dept span { color: var(--muted); font-size: 0.75rem; }
.dept.is-on {
  background: var(--pill-bg);
  color: var(--pill-fg);
}
.dept.is-on b, .dept.is-on span { color: inherit; }
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 14px;
}
.muted { color: var(--muted); }
@media (max-width: 800px) {
  .hero { grid-template-columns: 1fr; }
}
</style>
