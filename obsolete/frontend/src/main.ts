import { createApp } from 'vue'
import { Quasar, Notify, Dialog, Loading } from 'quasar'
import quasarLang from 'quasar/lang/en-US'
import iconSet from 'quasar/icon-set/material-icons'

import '@quasar/extras/material-icons/material-icons.css'
import 'quasar/src/css/index.sass'
import './css/app.scss'

import App from './App.vue'
import { createPinia } from 'pinia'
import router from './router'
import { useAuthStore } from './stores/auth'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(Quasar, {
  plugins: { Notify, Dialog, Loading },
  lang: quasarLang,
  iconSet,
  config: {
    brand: {
      primary: '#0f766e',
      secondary: '#1e293b',
      accent: '#0ea5e9',
      dark: '#0b1220',
      positive: '#059669',
      negative: '#dc2626',
      info: '#0284c7',
      warning: '#d97706'
    }
  }
})

const auth = useAuthStore()
auth.hydrate()

app.config.errorHandler = (err, _instance, info) => {
  console.error('MedCore UI error:', err, info)
}

app.mount('#q-app')
