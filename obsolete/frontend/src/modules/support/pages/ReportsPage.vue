<template>
  <q-page class="mc-page">
    <div class="text-h5 mc-brand q-mb-md">Reports</div>
    <div class="row q-col-gutter-md">
      <div class="col-12 col-md-6">
        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="row items-center justify-between">
            <div class="mc-section-title">Ticket volume</div>
            <q-select v-model="period" :options="periods" dense outlined emit-value map-options style="min-width: 140px" @update:model-value="loadVolume" />
          </div>
          <q-list dense>
            <q-item v-for="row in volume" :key="row.bucket">
              <q-item-section>{{ row.bucket }}</q-item-section>
              <q-item-section side>{{ row.count }}</q-item-section>
            </q-item>
          </q-list>
        </div>
      </div>
      <div class="col-12 col-md-6">
        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="mc-section-title">Category analysis</div>
          <q-list dense>
            <q-item v-for="row in categories" :key="row.category">
              <q-item-section>{{ row.category }}</q-item-section>
              <q-item-section side>{{ row.count }}</q-item-section>
            </q-item>
          </q-list>
        </div>
      </div>
      <div class="col-12">
        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="mc-section-title">Staff performance</div>
          <q-markup-table flat bordered>
            <thead>
              <tr>
                <th class="text-left">Staff</th>
                <th class="text-right">Assigned</th>
                <th class="text-right">Resolved</th>
                <th class="text-right">Overdue</th>
                <th class="text-right">Avg resolve (h)</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in staff" :key="s.user_id">
                <td>{{ s.staff }}</td>
                <td class="text-right">{{ s.assigned }}</td>
                <td class="text-right">{{ s.resolved }}</td>
                <td class="text-right">{{ s.overdue }}</td>
                <td class="text-right">{{ s.avg_resolution_hours ?? '—' }}</td>
              </tr>
            </tbody>
          </q-markup-table>
        </div>
      </div>
      <div class="col-12 col-md-6">
        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="mc-section-title">Department analysis</div>
          <q-list dense>
            <q-item v-for="row in departments" :key="row.department">
              <q-item-section>{{ row.department }}</q-item-section>
              <q-item-section side>{{ row.count }}</q-item-section>
            </q-item>
          </q-list>
        </div>
      </div>
      <div class="col-12 col-md-6">
        <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
          <div class="mc-section-title">SLA performance</div>
          <div class="row q-col-gutter-md">
            <div class="col-4"><div class="mc-stat"><div class="mc-stat__value">{{ sla.within_sla }}</div><div class="mc-stat__label">Within SLA</div></div></div>
            <div class="col-4"><div class="mc-stat"><div class="mc-stat__value">{{ sla.near_sla }}</div><div class="mc-stat__label">Near SLA</div></div></div>
            <div class="col-4"><div class="mc-stat"><div class="mc-stat__value">{{ sla.breached_sla }}</div><div class="mc-stat__label">Breached</div></div></div>
          </div>
        </div>
      </div>
    </div>
  </q-page>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import api from '@/boot/axios'

const period = ref('monthly')
const periods = [
  { label: 'Daily', value: 'daily' },
  { label: 'Weekly', value: 'weekly' },
  { label: 'Monthly', value: 'monthly' },
  { label: 'Quarterly', value: 'quarterly' },
  { label: 'Yearly', value: 'yearly' }
]
const volume = ref<any[]>([])
const categories = ref<any[]>([])
const staff = ref<any[]>([])
const departments = ref<any[]>([])
const sla = ref({ within_sla: 0, near_sla: 0, breached_sla: 0 })

async function loadVolume() {
  const { data } = await api.get('/api/v1/reports/volume', { params: { period: period.value } })
  volume.value = data.data
}

onMounted(async () => {
  await loadVolume()
  const [c, s, d, sl] = await Promise.all([
    api.get('/api/v1/reports/categories'),
    api.get('/api/v1/reports/staff-performance'),
    api.get('/api/v1/reports/departments'),
    api.get('/api/v1/reports/sla')
  ])
  categories.value = c.data
  staff.value = s.data
  departments.value = d.data
  sla.value = sl.data
})
</script>
