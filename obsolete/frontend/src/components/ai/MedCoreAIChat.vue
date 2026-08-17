<template>
  <div class="mc-ai-chat" :class="{ 'mc-ai-chat--tall': tall }">
    <div class="mc-ai-chat__header row items-center justify-between">
      <div>
        <div class="text-subtitle1 text-weight-bold">{{ title }}</div>
        <div class="text-caption text-grey-7">{{ subtitle }}</div>
      </div>
      <div class="row items-center q-gutter-xs">
        <q-badge v-if="toolUsed" color="teal" outline>{{ toolUsed }}</q-badge>
        <q-badge outline color="teal">Suggestions only</q-badge>
      </div>
    </div>

    <q-banner v-if="sessionWarning" dense class="bg-amber-1 text-amber-10" style="border-bottom: 1px solid var(--mc-line)">
      <template #avatar><q-icon name="info" color="amber-9" /></template>
      {{ sessionWarning }}
    </q-banner>

    <div ref="scrollEl" class="mc-ai-chat__messages">
      <div v-if="!messages.length" class="text-grey-6 q-pa-md">
        {{ emptyHint }}
      </div>
      <div v-for="(m, idx) in messages" :key="idx" class="mc-ai-chat__turn" :class="`is-${m.role}`">
        <div class="text-caption text-weight-medium q-mb-xs">{{ m.role === 'user' ? 'You' : 'MedCore AI' }}</div>
        <div style="white-space: pre-wrap">{{ m.content }}</div>
      </div>
      <div v-if="loading" class="text-grey-6 q-pa-sm">
        Thinking… local model can take up to a minute on first reply.
      </div>
    </div>

    <AIResponse
      v-if="lastError"
      class="q-ma-sm"
      :ok="false"
      :error="lastError"
      disclaimer="Your ticketing system remains fully operational."
    />

    <div v-if="createdTicket" class="q-pa-sm">
      <q-banner class="bg-teal-1 text-teal-10 rounded-borders" rounded>
        <div class="text-weight-bold">Ticket created</div>
        <div>Number: <strong>{{ createdTicket.ticket_number }}</strong></div>
        <div>PIN: <strong>{{ createdTicket.access_pin }}</strong></div>
        <div class="text-caption q-mt-xs">Save these — use Track Ticket anytime. This chat is session-only.</div>
        <q-btn class="q-mt-sm" color="primary" unelevated dense label="Track this ticket" :to="`/track?ticket=${createdTicket.ticket_number}`" />
      </q-banner>
    </div>

    <div class="mc-ai-chat__composer column q-gutter-sm">
      <div class="row q-gutter-sm items-end">
        <q-input
          v-model="draft"
          class="col"
          outlined
          dense
          autogrow
          :placeholder="placeholder"
          :disable="loading"
          @keyup.enter.exact.prevent="send"
        />
        <q-btn color="primary" unelevated label="Send" :loading="loading" :disable="!draft.trim()" @click="send" />
      </div>
      <div v-if="channel === 'public_pre_ticket'" class="row q-gutter-sm">
        <q-btn
          color="primary"
          outline
          icon="confirmation_number"
          label="Create ticket from this chat"
          :disable="loading || !!createdTicket"
          @click="openCreateDialog"
        />
        <q-btn flat color="primary" label="Manual report form" to="/report" />
      </div>
    </div>

    <q-dialog v-model="createOpen" persistent>
      <q-card style="min-width: 340px; max-width: 520px">
        <q-card-section>
          <div class="text-h6">Create ticket from chat</div>
          <div class="text-caption text-grey-7">
            MedCore AI will file this with ICT and return a ticket number + PIN. No login required.
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-md">
          <q-input v-model="ticketForm.requester_name" label="Your name *" outlined dense />
          <q-select
            v-model="ticketForm.department_id"
            :options="departments"
            label="Department *"
            outlined
            dense
            emit-value
            map-options
          />
          <q-select
            v-model="ticketForm.category_id"
            :options="categories"
            label="Category"
            outlined
            dense
            emit-value
            map-options
            clearable
          />
          <q-select
            v-model="ticketForm.priority_id"
            :options="priorities"
            label="Priority"
            outlined
            dense
            emit-value
            map-options
            clearable
          />
          <q-input
            v-model="ticketForm.extras"
            label="Anything else to add? (optional)"
            outlined
            dense
            autogrow
            type="textarea"
          />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancel" v-close-popup />
          <q-btn
            color="primary"
            unelevated
            label="Create ticket"
            :loading="creating"
            :disable="!ticketForm.requester_name.trim() || !ticketForm.department_id"
            @click="createFromChat"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import api from '@/boot/axios'
import AIResponse from '@/components/ai/AIResponse.vue'

const props = withDefaults(
  defineProps<{
    module?: string
    contextId?: number | string | null
    channel?: 'support' | 'public_pre_ticket' | 'agent'
    title?: string
    subtitle?: string
    emptyHint?: string
    placeholder?: string
    sessionWarning?: string | null
    tall?: boolean
  }>(),
  {
    module: 'ticketing',
    contextId: null,
    channel: 'public_pre_ticket',
    title: 'MedCore AI',
    subtitle: 'Ask questions before you report an issue',
    emptyHint: 'Describe your problem. MedCore AI can suggest quick checks before you create a ticket.',
    placeholder: 'Ask MedCore AI…',
    sessionWarning: null,
    tall: false
  }
)

const emit = defineEmits<{ (e: 'response', payload: any): void }>()

const draft = ref('')
const loading = ref(false)
const creating = ref(false)
const lastError = ref<string | null>(null)
const conversationId = ref<number | null>(null)
const messages = ref<{ role: 'user' | 'assistant'; content: string }[]>([])
const scrollEl = ref<HTMLElement | null>(null)
const toolUsed = ref<string | null>(null)
const offerCreate = ref(false)
const createOpen = ref(false)
const createdTicket = ref<{ ticket_number: string; access_pin: string } | null>(null)

const departments = ref<{ label: string; value: number }[]>([])
const categories = ref<{ label: string; value: number }[]>([])
const priorities = ref<{ label: string; value: number }[]>([])
const ticketForm = ref({
  requester_name: '',
  department_id: null as number | null,
  category_id: null as number | null,
  priority_id: null as number | null,
  extras: ''
})

const sessionWarning = computed(() => props.sessionWarning)

async function loadMeta() {
  if (props.channel !== 'public_pre_ticket') return
  try {
    const [d, c, p] = await Promise.all([
      api.get('/api/v1/public/departments'),
      api.get('/api/v1/public/categories'),
      api.get('/api/v1/public/priorities')
    ])
    departments.value = d.data.map((x: any) => ({ label: x.name, value: x.id }))
    categories.value = c.data.map((x: any) => ({ label: x.name, value: x.id }))
    priorities.value = p.data.map((x: any) => ({ label: x.name, value: x.id }))
  } catch {
    /* meta optional until create */
  }
}

onMounted(loadMeta)

function openCreateDialog() {
  createOpen.value = true
}

async function createFromChat() {
  if (!ticketForm.value.requester_name.trim() || !ticketForm.value.department_id) return
  creating.value = true
  lastError.value = null
  try {
    const { data } = await api.post(
      '/api/v1/ai/create-ticket-from-chat',
      {
        conversation_id: conversationId.value,
        requester_name: ticketForm.value.requester_name.trim(),
        department_id: ticketForm.value.department_id,
        category_id: ticketForm.value.category_id,
        priority_id: ticketForm.value.priority_id,
        extras: ticketForm.value.extras || null
      },
      { timeout: 180000 }
    )
    if (!data.ok) {
      lastError.value = data.error || 'Could not create ticket.'
      return
    }
    createOpen.value = false
    createdTicket.value = {
      ticket_number: data.ticket_number,
      access_pin: data.access_pin
    }
    if (data.content) {
      messages.value.push({ role: 'assistant', content: data.content })
    }
    conversationId.value = data.conversation_id || conversationId.value
    emit('response', data)
  } catch (e: any) {
    lastError.value = e?.response?.data?.detail || 'Could not create ticket from this chat.'
  } finally {
    creating.value = false
    await nextTick()
    scrollEl.value && (scrollEl.value.scrollTop = scrollEl.value.scrollHeight)
  }
}

async function send() {
  const text = draft.value.trim()
  if (!text || loading.value) return
  loading.value = true
  lastError.value = null
  messages.value.push({ role: 'user', content: text })
  draft.value = ''
  await nextTick()
  scrollEl.value && (scrollEl.value.scrollTop = scrollEl.value.scrollHeight)

  try {
    const { data } = await api.post(
      '/api/v1/ai/chat',
      {
        message: text,
        module: props.module,
        context_id: props.contextId,
        conversation_id: conversationId.value,
        channel: props.channel
      },
      { timeout: 180000 }
    )
    if (!data.ok) {
      lastError.value = data.error || 'MedCore AI is currently unavailable.'
      messages.value.pop()
      draft.value = text
    } else {
      conversationId.value = data.conversation_id || conversationId.value
      messages.value.push({ role: 'assistant', content: data.content })
      toolUsed.value = data.tool_used || null
      offerCreate.value = !!data.offer_create_ticket
      if (data.offer_create_ticket && props.channel === 'public_pre_ticket' && !createdTicket.value) {
        // Soft prompt — user still confirms via button
      }
      emit('response', data)
    }
  } catch (e: any) {
    const timedOut = e?.code === 'ECONNABORTED' || String(e?.message || '').includes('timeout')
    lastError.value = timedOut
      ? 'MedCore AI is still processing (local model is slow). Please try again — replies can take up to a minute.'
      : 'MedCore AI is currently unavailable. Your ticketing system is still fully operational. Please try again later.'
    messages.value.pop()
    draft.value = text
  } finally {
    loading.value = false
    await nextTick()
    scrollEl.value && (scrollEl.value.scrollTop = scrollEl.value.scrollHeight)
  }
}

watch(
  () => props.contextId,
  () => {
    conversationId.value = null
    messages.value = []
    lastError.value = null
    toolUsed.value = null
    createdTicket.value = null
  }
)

defineExpose({ sendPreset, openCreateDialog })

async function sendPreset(text: string) {
  draft.value = text
  await send()
}
</script>

<style scoped lang="scss">
.mc-ai-chat {
  display: flex;
  flex-direction: column;
  min-height: 420px;
  max-height: 640px;
  border: 1px solid var(--mc-line);
  border-radius: 1rem;
  background: rgba(255, 255, 255, 0.92);
  overflow: hidden;
}
.mc-ai-chat--tall {
  min-height: calc(100vh - 220px);
  max-height: calc(100vh - 140px);
}
.mc-ai-chat__header {
  padding: 0.85rem 1rem;
  border-bottom: 1px solid var(--mc-line);
  background: linear-gradient(90deg, rgba(15, 118, 110, 0.08), rgba(30, 41, 59, 0.04));
}
.mc-ai-chat__messages {
  flex: 1;
  overflow: auto;
  padding: 0.75rem;
}
.mc-ai-chat__turn {
  margin-bottom: 0.75rem;
  padding: 0.65rem 0.8rem;
  border-radius: 0.75rem;
}
.mc-ai-chat__turn.is-user {
  background: #f1f5f9;
}
.mc-ai-chat__turn.is-assistant {
  background: rgba(15, 118, 110, 0.08);
  border: 1px dashed rgba(15, 118, 110, 0.35);
}
.mc-ai-chat__composer {
  padding: 0.75rem;
  border-top: 1px solid var(--mc-line);
}
</style>
