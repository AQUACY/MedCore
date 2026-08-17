<template>
  <q-page class="mc-page">
    <div class="text-h5 mc-brand q-mb-md">Configuration</div>
    <div class="row q-col-gutter-md">
      <div class="col-12 col-md-4">
        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="mc-section-title">Categories</div>
          <q-list dense>
            <q-item v-for="c in categories" :key="c.id">
              <q-item-section>{{ c.name }}</q-item-section>
              <q-item-section side>
                <q-badge :color="c.is_active ? 'positive' : 'grey'">{{ c.is_active ? 'Active' : 'Off' }}</q-badge>
              </q-item-section>
            </q-item>
          </q-list>
          <q-separator class="q-my-md" />
          <q-input v-model="cat.code" dense outlined label="Code" class="q-mb-sm" />
          <q-input v-model="cat.name" dense outlined label="Name" class="q-mb-sm" />
          <q-btn color="primary" unelevated label="Add category" @click="addCategory" />
        </div>
      </div>
      <div class="col-12 col-md-4">
        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="mc-section-title">Priorities</div>
          <q-list dense>
            <q-item v-for="p in priorities" :key="p.id">
              <q-item-section>
                <q-item-label>{{ p.name }}</q-item-label>
                <q-item-label caption>{{ p.description }}</q-item-label>
              </q-item-section>
            </q-item>
          </q-list>
        </div>
      </div>
      <div class="col-12 col-md-4">
        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="mc-section-title">SLA rules</div>
          <q-list dense>
            <q-item v-for="s in sla" :key="s.id">
              <q-item-section>
                Priority #{{ s.priority_id }} — ack {{ s.acknowledge_minutes }}m / resolve {{ s.resolve_minutes }}m
              </q-item-section>
            </q-item>
          </q-list>
          <div class="mc-section-title q-mt-lg">Escalation rules</div>
          <q-list dense>
            <q-item v-for="e in escalation" :key="e.id">
              <q-item-section>
                <q-item-label>{{ e.name }}</q-item-label>
                <q-item-label caption>{{ e.trigger_type }} @ {{ e.threshold_minutes }}m → {{ e.escalate_to_role }}</q-item-label>
              </q-item-section>
            </q-item>
          </q-list>
        </div>
      </div>
    </div>
  </q-page>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { Notify } from 'quasar'
import api from '@/boot/axios'

const categories = ref<any[]>([])
const priorities = ref<any[]>([])
const sla = ref<any[]>([])
const escalation = ref<any[]>([])
const cat = reactive({ code: '', name: '' })

async function load() {
  const [c, p, s, e] = await Promise.all([
    api.get('/api/v1/config/categories'),
    api.get('/api/v1/config/priorities'),
    api.get('/api/v1/config/sla-rules'),
    api.get('/api/v1/config/escalation-rules')
  ])
  categories.value = c.data
  priorities.value = p.data
  sla.value = s.data
  escalation.value = e.data
}

async function addCategory() {
  await api.post('/api/v1/config/categories', cat)
  Notify.create({ type: 'positive', message: 'Category added' })
  cat.code = ''
  cat.name = ''
  await load()
}

onMounted(load)
</script>
