<template>
  <q-page class="mc-page">
    <div class="row items-center justify-between q-mb-md">
      <div class="text-h5 mc-brand">Notifications</div>
      <q-btn flat color="primary" label="Mark all read" @click="markAll" />
    </div>
    <q-list bordered class="bg-white" style="border-radius: 1rem">
      <q-item v-for="n in items" :key="n.id" clickable @click="open(n)">
        <q-item-section>
          <q-item-label :class="{ 'text-weight-bold': !n.is_read }">{{ n.title }}</q-item-label>
          <q-item-label caption>{{ n.message }}</q-item-label>
        </q-item-section>
        <q-item-section side>
          <div class="text-caption">{{ new Date(n.created_at).toLocaleString() }}</div>
        </q-item-section>
      </q-item>
    </q-list>
  </q-page>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '@/boot/axios'

const items = ref<any[]>([])
const router = useRouter()

async function load() {
  const { data } = await api.get('/api/v1/notifications')
  items.value = data
}

async function markAll() {
  await api.post('/api/v1/notifications/read-all')
  await load()
}

async function open(n: any) {
  if (!n.is_read) await api.post(`/api/v1/notifications/${n.id}/read`)
  if (n.ticket_id) router.push(`/app/tickets/${n.ticket_id}`)
}

onMounted(load)
</script>
