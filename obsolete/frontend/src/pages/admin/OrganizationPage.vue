<template>
  <q-page class="mc-page">
    <div class="text-h5 mc-brand q-mb-md">Organization</div>
    <div class="row q-col-gutter-md">
      <div class="col-12 col-md-4">
        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="mc-section-title">Departments</div>
          <q-list dense>
            <q-item v-for="d in departments" :key="d.id"><q-item-section>{{ d.name }}</q-item-section></q-item>
          </q-list>
          <q-separator class="q-my-md" />
          <q-input v-model="dept.code" dense outlined label="Code" class="q-mb-sm" />
          <q-input v-model="dept.name" dense outlined label="Name" class="q-mb-sm" />
          <q-btn color="primary" unelevated label="Add department" @click="addDept" />
        </div>
      </div>
      <div class="col-12 col-md-4">
        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="mc-section-title">Locations</div>
          <q-list dense>
            <q-item v-for="l in locations" :key="l.id"><q-item-section>{{ l.name }}</q-item-section></q-item>
          </q-list>
          <q-separator class="q-my-md" />
          <q-input v-model="loc.code" dense outlined label="Code" class="q-mb-sm" />
          <q-input v-model="loc.name" dense outlined label="Name" class="q-mb-sm" />
          <q-btn color="primary" unelevated label="Add location" @click="addLoc" />
        </div>
      </div>
      <div class="col-12 col-md-4">
        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="mc-section-title">Support teams</div>
          <q-list dense>
            <q-item v-for="t in teams" :key="t.id">
              <q-item-section>
                <q-item-label>{{ t.name }}</q-item-label>
                <q-item-label caption>{{ t.member_ids.length }} members</q-item-label>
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

const departments = ref<any[]>([])
const locations = ref<any[]>([])
const teams = ref<any[]>([])
const dept = reactive({ code: '', name: '' })
const loc = reactive({ code: '', name: '' })

async function load() {
  const [d, l, t] = await Promise.all([
    api.get('/api/v1/departments'),
    api.get('/api/v1/locations'),
    api.get('/api/v1/teams')
  ])
  departments.value = d.data
  locations.value = l.data
  teams.value = t.data
}

async function addDept() {
  await api.post('/api/v1/departments', dept)
  Notify.create({ type: 'positive', message: 'Department added' })
  dept.code = ''
  dept.name = ''
  await load()
}

async function addLoc() {
  await api.post('/api/v1/locations', loc)
  Notify.create({ type: 'positive', message: 'Location added' })
  loc.code = ''
  loc.name = ''
  await load()
}

onMounted(load)
</script>
