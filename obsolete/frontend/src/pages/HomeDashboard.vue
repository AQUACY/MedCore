<template>
  <q-page class="mc-page">
    <div class="mc-hero-panel q-mb-lg">
      <div class="text-h5 mc-brand">{{ greeting }}</div>
      <div class="text-body1 q-mt-sm" style="opacity: 0.9">
        {{ subtitle }}
      </div>
      <div class="q-mt-md row q-gutter-sm">
        <q-btn color="white" text-color="teal-9" unelevated icon="add" label="Create ticket" to="/app/tickets/new" />
        <q-btn outline color="white" label="View tickets" to="/app/tickets" />
      </div>
    </div>

    <div v-if="auth.hasPermission('dashboard.management') && management" class="q-mb-lg">
      <div class="mc-section-title">Management overview</div>
      <div class="row q-col-gutter-md">
        <div v-for="s in managementStats" :key="s.label" class="col-6 col-sm-4 col-md-2">
          <div class="mc-stat">
            <div class="mc-stat__value">{{ s.value }}</div>
            <div class="mc-stat__label">{{ s.label }}</div>
          </div>
        </div>
      </div>
      <div class="q-mt-lg">
        <div class="mc-section-title">Support team workload</div>
        <q-markup-table flat bordered class="bg-white">
          <thead>
            <tr>
              <th class="text-left">Staff</th>
              <th class="text-right">Open</th>
              <th class="text-right">In Progress</th>
              <th class="text-right">Overdue</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="w in management.workload" :key="w.user_id">
              <td>{{ w.staff }}</td>
              <td class="text-right">{{ w.open }}</td>
              <td class="text-right">{{ w.in_progress }}</td>
              <td class="text-right">{{ w.overdue }}</td>
            </tr>
          </tbody>
        </q-markup-table>
      </div>
    </div>

    <div v-else-if="auth.hasPermission('dashboard.technician') && tech" class="q-mb-lg">
      <div class="mc-section-title">Technician queue</div>
      <div class="row q-col-gutter-md">
        <div class="col-12 col-md-6">
          <TicketMiniList title="Assigned to me" :items="tech.assigned" />
        </div>
        <div class="col-12 col-md-6">
          <TicketMiniList title="New / unassigned" :items="tech.new" />
        </div>
        <div class="col-12 col-md-6">
          <TicketMiniList title="Overdue" :items="tech.overdue" />
        </div>
        <div class="col-12 col-md-6">
          <TicketMiniList title="Critical" :items="tech.critical" />
        </div>
      </div>
    </div>

    <div v-else-if="staff">
      <div class="row q-col-gutter-md q-mb-md">
        <div class="col-6 col-md-3">
          <div class="mc-stat">
            <div class="mc-stat__value">{{ staff.open_count }}</div>
            <div class="mc-stat__label">My open tickets</div>
          </div>
        </div>
        <div class="col-6 col-md-3">
          <div class="mc-stat">
            <div class="mc-stat__value">{{ staff.resolved_count }}</div>
            <div class="mc-stat__label">My resolved tickets</div>
          </div>
        </div>
      </div>
      <TicketMiniList title="Recent tickets" :items="staff.recent" />
    </div>
  </q-page>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import api from '@/boot/axios'
import { useAuthStore } from '@/stores/auth'
import TicketMiniList from '@/modules/support/components/TicketMiniList.vue'

const auth = useAuthStore()
const staff = ref<any>(null)
const tech = ref<any>(null)
const management = ref<any>(null)

const greeting = computed(() => `Welcome, ${auth.user?.full_name?.split(' ')[0] || 'colleague'}`)
const subtitle = computed(() => {
  if (auth.hasPermission('dashboard.management')) return 'Monitor open work, workload, and SLA risk across support.'
  if (auth.hasPermission('dashboard.technician')) return 'Pick up, progress, and resolve assigned tickets.'
  return 'Track your issues from report to resolution.'
})

const managementStats = computed(() => {
  if (!management.value) return []
  const m = management.value
  return [
    { label: 'Total', value: m.total_tickets },
    { label: 'Open', value: m.open_tickets },
    { label: 'Unassigned', value: m.unassigned_tickets },
    { label: 'Critical', value: m.critical_tickets },
    { label: 'Overdue', value: m.overdue_tickets },
    {
      label: 'Avg resolve (h)',
      value: m.avg_resolution_hours ?? '—'
    }
  ]
})

onMounted(async () => {
  if (auth.hasPermission('dashboard.management')) {
    const { data } = await api.get('/api/v1/dashboards/management')
    management.value = data
  } else if (auth.hasPermission('dashboard.technician')) {
    const { data } = await api.get('/api/v1/dashboards/technician')
    tech.value = data
  } else {
    const { data } = await api.get('/api/v1/dashboards/staff')
    staff.value = data
  }
})
</script>
