import { createRouter, createWebHistory } from 'vue-router'
import { api } from '../lib/api'
import LoginView from '../views/LoginView.vue'
import DiscoverView from '../views/DiscoverView.vue'
import DocumentView from '../views/DocumentView.vue'
import MyWorkView from '../views/MyWorkView.vue'
import ComposeView from '../views/ComposeView.vue'
import GovernanceView from '../views/GovernanceView.vue'
import ProfileView from '../views/ProfileView.vue'
import EventsView from '../views/EventsView.vue'
import EventDetailView from '../views/EventDetailView.vue'
import AssistantView from '../views/AssistantView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: LoginView, meta: { public: true } },
    { path: '/', name: 'discover', component: DiscoverView },
    { path: '/assistant', name: 'assistant', component: AssistantView },
    { path: '/work', name: 'work', component: MyWorkView },
    { path: '/compose', name: 'compose', component: ComposeView },
    { path: '/governance', name: 'governance', component: GovernanceView },
    { path: '/profile', name: 'profile', component: ProfileView },
    { path: '/events', name: 'events', component: EventsView },
    { path: '/events/:eventId', name: 'event', component: EventDetailView, props: true },
    { path: '/documents/:documentRef', name: 'document', component: DocumentView, props: true },
  ],
})

router.beforeEach((to) => {
  if (to.meta.public) return true
  if (!api.token()) return { name: 'login', query: { next: to.fullPath } }
  return true
})

export default router
