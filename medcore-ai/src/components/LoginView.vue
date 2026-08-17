<script setup lang="ts">
import { ref } from 'vue'
import { motion } from 'motion-v'
import { api } from '../lib/api'

const emit = defineEmits<{
  (e: 'success'): void
}>()

const username = ref('admin')
const password = ref('Admin@12345')
const loading = ref(false)
const error = ref('')

async function submit() {
  loading.value = true
  error.value = ''
  try {
    await api.login(username.value.trim(), password.value)
    emit('success')
  } catch (e: any) {
    error.value = e?.message || 'Login failed'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="login">
    <motion.div
      class="login__card glass-strong"
      :initial="{ opacity: 0, y: 16 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ type: 'spring', stiffness: 240, damping: 22 }"
    >
      <div class="login__brand">MedCore AI</div>
      <h1>Sign in</h1>
      <p>Use your MedCore identity. Connected systems inherit this session.</p>

      <label>
        Username
        <input v-model="username" autocomplete="username" @keydown.enter="submit" />
      </label>
      <label>
        Password
        <input v-model="password" type="password" autocomplete="current-password" @keydown.enter="submit" />
      </label>

      <p v-if="error" class="login__error">{{ error }}</p>

      <motion.button
        class="login__btn"
        type="button"
        :disabled="loading"
        :whileHover="{ y: -1 }"
        :whilePress="{ scale: 0.98 }"
        @click="submit"
      >
        {{ loading ? 'Signing in…' : 'Continue' }}
      </motion.button>

      <div class="login__hint">
        Seed accounts: admin / Admin@12345 · tech1 / Tech@12345 · staff1 / Staff@12345
      </div>
    </motion.div>
  </section>
</template>

<style scoped>
.login {
  height: 100%;
  display: grid;
  place-items: center;
  padding: 20px;
}

.login__card {
  width: min(420px, 100%);
  border-radius: var(--radius-xl);
  padding: 28px 24px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.login__brand {
  font-family: var(--font-display);
  font-weight: 700;
  letter-spacing: -0.03em;
  color: var(--teal);
}

.login__card h1 {
  margin: 0;
  font-family: var(--font-display);
  font-size: 1.7rem;
  letter-spacing: -0.03em;
  color: var(--ink);
}

.login__card p {
  margin: 0;
  color: var(--muted);
  line-height: 1.45;
}

label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 0.85rem;
  font-weight: 550;
  color: var(--muted);
}

input {
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 14px;
  padding: 12px 14px;
  outline: none;
}

input:focus {
  border-color: var(--teal-bright);
}

.login__btn {
  margin-top: 6px;
  border-radius: 999px;
  padding: 12px 16px;
  background: var(--cta-bg);
  color: var(--cta-fg);
  font-weight: 600;
}

.login__btn:disabled {
  opacity: 0.7;
}

.login__error {
  color: #dc2626 !important;
  font-size: 0.88rem !important;
}

.login__hint {
  margin-top: 4px;
  font-size: 0.75rem;
  color: var(--muted);
  line-height: 1.4;
}
</style>
