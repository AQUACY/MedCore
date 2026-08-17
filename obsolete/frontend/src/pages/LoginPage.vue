<template>
  <q-layout view="hHh lpR fFf" class="login-layout">
    <q-page-container>
      <q-page class="login-page flex flex-center">
        <div class="login-shell q-pa-lg">
          <div class="login-brand q-mb-lg">
            <div class="mc-brand text-h3 text-white">MedCore</div>
            <div class="text-subtitle1 text-blue-grey-2 q-mt-sm">Hospital Staff Support</div>
            <p class="text-body2 text-blue-grey-3 q-mt-md" style="max-width: 28rem">
              Report issues, track progress, and confirm resolution — one auditable place for hospital support.
            </p>
          </div>
          <q-form class="login-card q-pa-lg" @submit.prevent="onSubmit">
            <div class="text-h6 q-mb-md">Sign in</div>
            <q-input v-model="username" label="Username or email" outlined dense class="q-mb-md" autocomplete="username" />
            <q-input
              v-model="password"
              label="Password"
              type="password"
              outlined
              dense
              class="q-mb-md"
              autocomplete="current-password"
            />
            <q-banner v-if="error" class="bg-red-1 text-negative q-mb-md" rounded dense>{{ error }}</q-banner>
            <q-btn type="submit" color="primary" class="full-width" label="Sign in" :loading="loading" unelevated />
            <div class="text-caption text-grey-7 q-mt-md">
              Pilot users: admin / staff1 / tech1 / lead1
            </div>
          </q-form>
        </div>
      </q-page>
    </q-page-container>
  </q-layout>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const username = ref('admin')
const password = ref('Admin@12345')
const loading = ref(false)
const error = ref('')

async function onSubmit() {
  loading.value = true
  error.value = ''
  try {
    await auth.login(username.value, password.value)
    const redirect = (route.query.redirect as string) || '/app'
    await router.replace(redirect)
  } catch (e: unknown) {
    error.value = 'Invalid credentials or server unavailable'
  } finally {
    loading.value = false
  }
}
</script>

<style scoped lang="scss">
.login-layout {
  min-height: 100vh;
}
.login-page {
  min-height: 100vh;
  background:
    radial-gradient(900px 500px at 0% 0%, rgba(14, 165, 233, 0.25), transparent 55%),
    linear-gradient(145deg, #0b1220 0%, #115e59 48%, #0f172a 100%);
}
.login-shell {
  width: min(920px, 100%);
  display: grid;
  grid-template-columns: 1.1fr 0.9fr;
  gap: 1.5rem;
  align-items: center;
}
.login-card {
  background: rgba(255, 255, 255, 0.96);
  border-radius: 1.25rem;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.28);
}
@media (max-width: 800px) {
  .login-shell {
    grid-template-columns: 1fr;
  }
}
</style>
