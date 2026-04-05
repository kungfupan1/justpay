import { defineStore } from 'pinia'
import { ref } from 'vue'
import request from '../utils/request'
import router from '../router'

export const useUserStore = defineStore('user', () => {
  const token = ref(localStorage.getItem('token') || '')
  const username = ref('')
  const role = ref('')

  async function login(user: string, password: string) {
    const res = await request.post('/admin/login', { username: user, password })
    token.value = res.data.token
    username.value = res.data.admin.username
    role.value = res.data.admin.role
    localStorage.setItem('token', res.data.token)
  }

  async function getProfile() {
    const res = await request.get('/admin/profile')
    username.value = res.data.username
    role.value = res.data.role
  }

  function logout() {
    token.value = ''
    username.value = ''
    role.value = ''
    localStorage.removeItem('token')
    router.push('/login')
  }

  return { token, username, role, login, getProfile, logout }
})
