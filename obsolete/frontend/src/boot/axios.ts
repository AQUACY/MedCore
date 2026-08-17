import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || '',
  timeout: 30000
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('mc_access_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

api.interceptors.response.use(
  (r) => r,
  async (error) => {
    if (error.response?.status === 401) {
      const refresh = localStorage.getItem('mc_refresh_token')
      if (refresh && !error.config._retry) {
        error.config._retry = true
        try {
          const { data } = await axios.post('/api/v1/auth/refresh', { refresh_token: refresh })
          localStorage.setItem('mc_access_token', data.access_token)
          localStorage.setItem('mc_refresh_token', data.refresh_token)
          error.config.headers.Authorization = `Bearer ${data.access_token}`
          return api.request(error.config)
        } catch {
          localStorage.removeItem('mc_access_token')
          localStorage.removeItem('mc_refresh_token')
          if (location.pathname !== '/login') location.href = '/login'
        }
      }
    }
    return Promise.reject(error)
  }
)

export default api
