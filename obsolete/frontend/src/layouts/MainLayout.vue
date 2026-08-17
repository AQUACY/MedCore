<template>
  <q-layout view="hHh LpR lFf" class="mc-layout">
    <q-header elevated class="mc-header text-white">
      <q-toolbar>
        <q-btn flat dense round icon="menu" aria-label="Menu" @click="leftDrawer = !leftDrawer" />
        <q-toolbar-title class="mc-brand">MedCore</q-toolbar-title>
        <q-btn flat dense icon="notifications" to="/app/notifications">
          <q-badge v-if="unread > 0" color="negative" floating>{{ unread }}</q-badge>
        </q-btn>
        <q-btn flat dense :label="auth.user?.full_name || 'Account'" icon="person">
          <q-menu>
            <q-list style="min-width: 180px">
              <q-item>
                <q-item-section>
                  <q-item-label>{{ auth.user?.full_name }}</q-item-label>
                  <q-item-label caption>{{ roleLabel }}</q-item-label>
                </q-item-section>
              </q-item>
              <q-separator />
              <q-item clickable v-close-popup @click="onLogout">
                <q-item-section avatar><q-icon name="logout" /></q-item-section>
                <q-item-section>Sign out</q-item-section>
              </q-item>
            </q-list>
          </q-menu>
        </q-btn>
      </q-toolbar>
    </q-header>

    <q-drawer v-model="leftDrawer" show-if-above bordered :width="260" class="mc-drawer">
      <div class="q-pa-md">
        <div class="text-caption text-grey-7">Hospital Staff Platform</div>
        <div class="text-h6 mc-brand text-teal-9">Support</div>
      </div>
      <q-list padding>
        <q-item clickable v-ripple to="/app" exact>
          <q-item-section avatar><q-icon name="dashboard" /></q-item-section>
          <q-item-section>Dashboard</q-item-section>
        </q-item>
        <q-item clickable v-ripple to="/app/tickets/new">
          <q-item-section avatar><q-icon name="add_circle" /></q-item-section>
          <q-item-section>Create ticket</q-item-section>
        </q-item>
        <q-item clickable v-ripple to="/app/tickets">
          <q-item-section avatar><q-icon name="confirmation_number" /></q-item-section>
          <q-item-section>Tickets</q-item-section>
        </q-item>
        <q-item clickable v-ripple to="/app/ai">
          <q-item-section avatar><q-icon name="smart_toy" /></q-item-section>
          <q-item-section>MedCore AI</q-item-section>
        </q-item>
        <q-item v-if="auth.hasPermission('report.view')" clickable v-ripple to="/app/reports">
          <q-item-section avatar><q-icon name="insights" /></q-item-section>
          <q-item-section>Reports</q-item-section>
        </q-item>
        <q-separator v-if="showAdmin" class="q-my-sm" />
        <q-item-label v-if="showAdmin" header>Administration</q-item-label>
        <q-item v-if="auth.hasPermission('user.manage')" clickable v-ripple to="/app/admin/users">
          <q-item-section avatar><q-icon name="group" /></q-item-section>
          <q-item-section>Users</q-item-section>
        </q-item>
        <q-item v-if="auth.hasPermission('org.manage')" clickable v-ripple to="/app/admin/organization">
          <q-item-section avatar><q-icon name="apartment" /></q-item-section>
          <q-item-section>Organization</q-item-section>
        </q-item>
        <q-item v-if="auth.hasPermission('config.manage')" clickable v-ripple to="/app/admin/config">
          <q-item-section avatar><q-icon name="tune" /></q-item-section>
          <q-item-section>Configuration</q-item-section>
        </q-item>
        <q-item v-if="auth.hasPermission('audit.view')" clickable v-ripple to="/app/admin/audit">
          <q-item-section avatar><q-icon name="history" /></q-item-section>
          <q-item-section>Audit Log</q-item-section>
        </q-item>
      </q-list>
    </q-drawer>

    <q-page-container>
      <router-view v-slot="{ Component }">
        <transition name="fade" mode="out-in">
          <component :is="Component" />
        </transition>
      </router-view>
    </q-page-container>
  </q-layout>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '@/boot/axios'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const leftDrawer = ref(true)
const unread = ref(0)

const roleLabel = computed(() => (auth.user?.roles || []).map((r) => r.name).join(', '))
const showAdmin = computed(() =>
  auth.hasPermission('user.manage', 'org.manage', 'config.manage', 'audit.view')
)

async function loadUnread() {
  try {
    const { data } = await api.get('/api/v1/notifications')
    unread.value = data.filter((n: { is_read: boolean }) => !n.is_read).length
  } catch {
    unread.value = 0
  }
}

function onLogout() {
  auth.logout()
  router.push({ name: 'public-home' })
}

onMounted(loadUnread)
</script>

<style scoped lang="scss">
.mc-header {
  background: linear-gradient(90deg, #0f766e, #134e4a 55%, #1e293b);
}
.mc-drawer {
  background: rgba(255, 255, 255, 0.86);
  backdrop-filter: blur(10px);
}
</style>
