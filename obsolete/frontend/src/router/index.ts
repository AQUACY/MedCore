import { createRouter, createWebHistory, RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    component: () => import('@/layouts/PublicLayout.vue'),
    meta: { public: true },
    children: [
      { path: '', name: 'public-home', component: () => import('@/pages/public/PublicHomePage.vue') },
      { path: 'report', name: 'public-report', component: () => import('@/pages/public/PublicReportPage.vue') },
      { path: 'help', name: 'public-ai-help', component: () => import('@/pages/public/PublicAIHelpPage.vue') },
      { path: 'track', name: 'public-track', component: () => import('@/pages/public/PublicTrackPage.vue') }
    ]
  },
  {
    path: '/login',
    name: 'login',
    component: () => import('@/pages/LoginPage.vue'),
    meta: { public: true }
  },
  {
    path: '/app',
    component: () => import('@/layouts/MainLayout.vue'),
    children: [
      { path: '', name: 'home', component: () => import('@/pages/HomeDashboard.vue') },
      { path: 'tickets', name: 'tickets', component: () => import('@/modules/support/pages/TicketListPage.vue') },
      { path: 'tickets/new', name: 'ticket-new', component: () => import('@/modules/support/pages/TicketCreatePage.vue') },
      { path: 'tickets/:id', name: 'ticket-detail', component: () => import('@/modules/support/pages/TicketDetailPage.vue') },
      { path: 'reports', name: 'reports', component: () => import('@/modules/support/pages/ReportsPage.vue'), meta: { permission: 'report.view' } },
      { path: 'admin/users', name: 'admin-users', component: () => import('@/pages/admin/UsersPage.vue'), meta: { permission: 'user.manage' } },
      { path: 'admin/organization', name: 'admin-org', component: () => import('@/pages/admin/OrganizationPage.vue'), meta: { permission: 'org.manage' } },
      { path: 'admin/config', name: 'admin-config', component: () => import('@/pages/admin/ConfigPage.vue'), meta: { permission: 'config.manage' } },
      { path: 'admin/audit', name: 'admin-audit', component: () => import('@/pages/admin/AuditPage.vue'), meta: { permission: 'audit.view' } },
      { path: 'notifications', name: 'notifications', component: () => import('@/pages/NotificationsPage.vue') },
      { path: 'ai', name: 'medcore-ai', component: () => import('@/pages/ai/MedCoreAIAgentPage.vue') }
    ]
  },
  { path: '/:catchAll(.*)*', component: () => import('@/pages/ErrorNotFound.vue'), meta: { public: true } }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (to.meta.public || to.matched.some((r) => r.meta.public)) return true
  if (!auth.accessToken) return { name: 'login', query: { redirect: to.fullPath } }
  if (!auth.user) {
    try {
      await auth.fetchMe()
    } catch {
      auth.logout()
      return { name: 'login' }
    }
  }
  const perm = to.meta.permission as string | undefined
  if (perm && !auth.hasPermission(perm)) return { name: 'home' }
  return true
})

export default router
