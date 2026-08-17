<template>
  <div class="bg-white q-pa-md" style="border-radius: 1rem; border: 1px solid var(--mc-line)">
    <div class="mc-section-title">{{ title }}</div>
    <q-list v-if="items?.length" separator>
      <q-item v-for="t in items" :key="t.id" clickable :to="`/app/tickets/${t.id}`">
        <q-item-section>
          <q-item-label>{{ t.ticket_number }}</q-item-label>
          <q-item-label caption>{{ t.title }}</q-item-label>
        </q-item-section>
        <q-item-section side>
          <q-badge v-if="t.is_overdue" color="negative">Overdue</q-badge>
        </q-item-section>
      </q-item>
    </q-list>
    <div v-else class="text-grey-6">No tickets</div>
  </div>
</template>

<script setup lang="ts">
defineProps<{ title: string; items: any[] }>()
</script>
