<script setup lang="ts">
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { motion } from 'motion-v'
import { useAuth } from '../stores/auth'
import SealMark from '../components/SealMark.vue'

const auth = useAuth()
const router = useRouter()
const route = useRoute()
const username = ref('staff1')
const password = ref('Staff@12345')
const loading = ref(false)
const error = ref('')

async function submit() {
  loading.value = true
  error.value = ''
  try {
    await auth.login(username.value.trim(), password.value)
    const next = typeof route.query.next === 'string' ? route.query.next : '/'
    await router.replace(next)
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Sign in failed'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="login">
    <div class="login__copy">
      <SealMark />
      <p class="eyebrow">MedCore Knowledge</p>
      <h1>The hospital’s official memory.</h1>
      <p class="lede">Find the current approved document. Not a file drive — governed knowledge with a seal, a version, and a trail.</p>
    </div>
    <motion.div
      class="login__card glass-strong"
      :initial="{ opacity: 0, transform: 'translateY(18px)' }"
      :animate="{ opacity: 1, transform: 'translateY(0px)' }"
      :transition="{ type: 'spring', visualDuration: 0.45, bounce: 0.08 }"
    >
      <div class="brand">Sign in</div>
      <p class="quiet">Same hospital account as MedCore AI. Sign-in also connects the assistant so you can act in natural language.</p>
      <label>
        Username
        <input v-model="username" autocomplete="username" @keydown.enter="submit" />
      </label>
      <label>
        Password
        <input v-model="password" type="password" autocomplete="current-password" @keydown.enter="submit" />
      </label>
      <p v-if="error" class="err">{{ error }}</p>
      <motion.button class="cta" :disabled="loading" :whileHover="{ y: -1 }" :whileTap="{ scale: 0.98 }" @click="submit">
        {{ loading ? 'Signing in…' : 'Continue' }}
      </motion.button>
      <div class="hint">staff1 / Staff@12345 · pharmappr / PharmAppr@12345 · admin / Admin@12345</div>
    </motion.div>
  </section>
</template>

<style scoped>
.login {
  height: 100%;
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(320px, 440px);
  gap: 32px;
  align-items: center;
  padding: 28px 36px;
}
.login__copy { max-width: 520px; }
.eyebrow {
  margin: 8px 0 10px;
  color: var(--teal);
  font-weight: 650;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  font-size: 0.75rem;
}
h1 {
  margin: 0 0 12px;
  font-family: var(--font-display);
  font-size: clamp(2rem, 4vw, 3.1rem);
  letter-spacing: -0.05em;
  line-height: 1.05;
  color: var(--ink);
}
.lede { margin: 0; color: var(--muted); line-height: 1.5; font-size: 1.05rem; }
.login__card {
  width: 100%;
  border-radius: 32px;
  padding: 28px 24px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.brand {
  font-family: var(--font-display);
  font-weight: 700;
  color: var(--ink);
  letter-spacing: -0.03em;
  font-size: 1.2rem;
}
.quiet { margin: 0; color: var(--muted); font-size: 0.9rem; }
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
input:focus { border-color: var(--teal-bright); }
.cta {
  margin-top: 6px;
  border-radius: 999px;
  padding: 12px 16px;
  background: var(--cta-bg);
  color: var(--cta-fg);
  font-weight: 600;
}
.err { color: #dc2626 !important; font-size: 0.88rem !important; }
.hint { font-size: 0.75rem; color: var(--muted); line-height: 1.4; }
@media (max-width: 840px) {
  .login { grid-template-columns: 1fr; padding: 16px; }
}
</style>
