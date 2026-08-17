<script setup lang="ts">
import { ref } from 'vue'
import { motion } from 'motion-v'
import { api } from '../lib/api'
import { useAuth } from '../stores/auth'

const auth = useAuth()
const name = ref(auth.user?.full_name || '')
const phone = ref(auth.user?.phone || '')
const current = ref('')
const next = ref('')
const error = ref('')
const notice = ref('')
const busy = ref(false)

async function save() {
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    const user = await api.updateProfile({
      full_name: name.value.trim(),
      phone: phone.value.trim() || undefined,
      current_password: next.value ? current.value : undefined,
      new_password: next.value || undefined,
    })
    auth.user = user
    current.value = ''
    next.value = ''
    notice.value = 'Saved.'
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Could not save'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="profile k-scroll">
    <h1>Your profile</h1>
    <p class="lede">Change how you appear on Knowledge, or set a new password.</p>
    <form class="glass-strong form" @submit.prevent="save">
      <label>Full name <input v-model="name" required /></label>
      <label>Phone <input v-model="phone" /></label>
      <p class="meta">{{ auth.user?.username }} · {{ auth.user?.department?.name || 'No department' }}</p>
      <label>Current password <input v-model="current" type="password" autocomplete="current-password" /></label>
      <label>New password <input v-model="next" type="password" minlength="8" autocomplete="new-password" /></label>
      <p v-if="notice" class="ok">{{ notice }}</p>
      <p v-if="error" class="err">{{ error }}</p>
      <motion.button class="cta" :disabled="busy" :whileHover="{ y: -1 }">{{ busy ? 'Saving…' : 'Save' }}</motion.button>
    </form>
  </div>
</template>

<style scoped>
.profile { padding: 8px 8px 32px; max-width: 520px; }
h1 { margin: 0; font-family: var(--font-display); letter-spacing: -0.04em; color: var(--ink); }
.lede { color: var(--muted); }
.form { margin-top: 16px; border-radius: 28px; padding: 22px; display: flex; flex-direction: column; gap: 12px; }
label { display: flex; flex-direction: column; gap: 6px; font-size: 0.85rem; color: var(--muted); font-weight: 550; }
input {
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 14px;
  padding: 10px 12px;
}
.meta { margin: 0; color: var(--muted); font-size: 0.82rem; }
.cta { align-self: flex-start; border-radius: 999px; padding: 10px 18px; background: var(--cta-bg); color: var(--cta-fg); font-weight: 600; }
.ok { color: var(--teal); margin: 0; }
.err { color: #dc2626; margin: 0; }
</style>
