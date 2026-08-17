<template>
  <q-page class="mc-page" style="max-width: 960px">
    <div class="row items-end justify-between q-mb-md">
      <div>
        <div class="text-h5 mc-brand">MedCore AI</div>
        <div class="text-grey-7">
          Signed in as {{ auth.user?.full_name }}. Ask for live ticket counts, assignments, or drafts — answers use your MedCore permissions.
        </div>
      </div>
    </div>

    <MedCoreAIChat
      channel="agent"
      module="ticketing"
      title="MedCore AI Agent"
      subtitle="Authenticated · same MedCore account"
      tall
      session-warning="Chat history in this browser session is temporary. Refresh clears the on-screen thread; your MedCore ticket data stays in the system."
      empty-hint="Try: “How many open, pending, and closed tickets?” or “Show open tickets assigned to tech1”."
      placeholder="Ask the agent…"
    />
  </q-page>
</template>

<script setup lang="ts">
import MedCoreAIChat from '@/components/ai/MedCoreAIChat.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
</script>
