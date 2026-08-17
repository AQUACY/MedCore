<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import { AnimatePresence, motion } from 'motion-v'
import IconRail from './components/IconRail.vue'
import GlassOrbs from './components/GlassOrbs.vue'
import { api } from './lib/api'
import { useAuth } from './stores/auth'

type Theme = 'light' | 'dark'

const auth = useAuth()
const route = useRoute()
const router = useRouter()
const theme = ref<Theme>('light')
const unreadWork = ref(0)

const isDark = computed(() => theme.value === 'dark')
const active = computed(() => {
  if (route.name === 'assistant') return 'assistant'
  if (route.name === 'work') return 'work'
  if (route.name === 'compose') return 'compose'
  if (route.name === 'governance') return 'governance'
  if (route.name === 'profile') return 'profile'
  if (route.name === 'events' || route.name === 'event') return 'events'
  return 'discover'
})

function applyTheme(next: Theme) {
  theme.value = next
  document.documentElement.setAttribute('data-theme', next)
  localStorage.setItem('medcore-ai-theme', next)
}

function toggleTheme() {
  applyTheme(theme.value === 'dark' ? 'light' : 'dark')
}

function navigate(view: string) {
  if (view === 'discover') router.push('/')
  else router.push(`/${view}`)
}

onMounted(async () => {
  const saved = localStorage.getItem('medcore-ai-theme') as Theme | null
  if (saved === 'dark' || saved === 'light') applyTheme(saved)
  else applyTheme(window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
  await auth.bootstrap()
  if (!auth.user && route.name !== 'login') await router.replace('/login')
  if (auth.user) {
    try {
      unreadWork.value = (await api.notices(true)).length
    } catch {
      unreadWork.value = 0
    }
  }
})
</script>

<template>
  <div class="app">
    <div class="mc-atmosphere" aria-hidden="true" />
    <GlassOrbs />
    <div class="shell" :class="{ 'is-login': route.name === 'login' }">
      <IconRail
        v-if="auth.user && route.name !== 'login'"
        :active="active"
        :dark="isDark"
        :initials="auth.initials"
        :show-work="true"
        :show-compose="auth.canAuthor"
        :show-govern="auth.canGovern"
        :unread-work="unreadWork"
        @navigate="navigate"
        @toggle-theme="toggleTheme"
      />
      <main class="stage glass">
        <div v-if="auth.booting" class="boot">Starting MedCore Knowledge…</div>
        <AnimatePresence v-else mode="wait">
          <motion.div
            :key="String(route.name)"
            class="stage__inner"
            :initial="{ opacity: 0, transform: 'translateY(10px)' }"
            :animate="{ opacity: 1, transform: 'translateY(0px)' }"
            :exit="{ opacity: 0, transform: 'translateY(-8px)' }"
            :transition="{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }"
          >
            <RouterView />
          </motion.div>
        </AnimatePresence>
        <div v-if="auth.user && route.name !== 'login'" class="session-bar">
          <span>{{ auth.user.full_name }} · {{ auth.user.facility?.document_prefix || 'AGH' }} · {{ auth.user.department?.name || 'Hospital' }}</span>
          <button type="button" @click="auth.logout(); router.push('/login')">Sign out</button>
        </div>
      </main>
    </div>
  </div>
</template>

<style scoped>
.app {
  position: relative;
  height: 100%;
  min-height: 100vh;
  padding: 18px;
}
.shell {
  position: relative;
  z-index: 1;
  height: calc(100vh - 36px);
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr);
  gap: 14px;
}
.shell.is-login { grid-template-columns: 1fr; }
.stage {
  border-radius: 32px;
  padding: 18px;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.shell.is-login .stage {
  background: transparent;
  border: 0;
  box-shadow: none;
  backdrop-filter: none;
  -webkit-backdrop-filter: none;
  padding: 0;
}
.stage__inner { flex: 1; min-height: 0; height: 100%; overflow: hidden; }
.boot {
  height: 100%;
  display: grid;
  place-items: center;
  color: var(--muted);
}
.session-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
  font-size: 0.78rem;
  color: var(--muted);
}
.session-bar button { color: var(--teal); font-weight: 600; }
</style>
