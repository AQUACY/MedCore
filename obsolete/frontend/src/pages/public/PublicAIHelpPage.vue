<template>
  <q-page class="mc-page" style="max-width: 960px">
    <div class="row items-end justify-between q-mb-md">
      <div>
        <div class="text-h4 mc-brand">MedCore AI</div>
        <div class="text-grey-7">
          Chat with the hospital support agent. No login needed for guidance — escalate to a ticket anytime.
        </div>
      </div>
      <q-btn flat color="primary" label="Support login" to="/login" />
    </div>

    <MedCoreAIChat
      channel="public_pre_ticket"
      module="ticketing"
      title="MedCore AI"
      subtitle="Guest session · troubleshooting & ticket creation"
      tall
      session-warning="This chat is session-only. Refreshing or closing the tab clears the conversation (like ChatGPT without an account). Tickets you create stay in MedCore — keep the ticket number and PIN."
      empty-hint="Example: “Wi‑Fi on Ward A won’t connect” or “Printer offline in Pharmacy”. If you need a password or hands-on IT help, ask me to create a ticket."
      placeholder="Message MedCore AI…"
    />

    <div class="q-mt-md row q-gutter-sm">
      <q-btn flat color="primary" label="Track a Ticket" to="/track" />
      <q-btn flat color="primary" label="Manual report form" to="/report" />
    </div>
  </q-page>
</template>

<script setup lang="ts">
import MedCoreAIChat from '@/components/ai/MedCoreAIChat.vue'
</script>
