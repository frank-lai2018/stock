import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { getAuthMe, loginAuth, registerAuth, logoutAuth, changePasswordAuth } from '../api'

export const useAuthStore = defineStore('auth', () => {
  const user = ref(null)
  const hasUsers = ref(true)
  const allowRegister = ref(true)
  const checked = ref(false)
  const loading = ref(false)
  let inflight = null

  const authenticated = computed(() => Boolean(user.value))
  const isAdmin = computed(() => user.value?.role === 'admin')
  const displayLabel = computed(() => user.value?.display_name || user.value?.username || '')

  async function fetchMe(force = false) {
    if (checked.value && !force) return authenticated.value
    if (inflight && !force) return inflight
    loading.value = true
    inflight = getAuthMe()
      .then((res) => {
        user.value = res?.authenticated ? res.user : null
        hasUsers.value = res?.has_users !== false
        allowRegister.value = res?.allow_register !== false
        checked.value = true
        return Boolean(user.value)
      })
      .catch(() => {
        user.value = null
        checked.value = true
        return false
      })
      .finally(() => {
        loading.value = false
        inflight = null
      })
    return inflight
  }

  async function ensureChecked() {
    return fetchMe(false)
  }

  async function login(payload) {
    const res = await loginAuth(payload)
    user.value = res.user
    hasUsers.value = true
    checked.value = true
    return res
  }

  async function register(payload) {
    const res = await registerAuth(payload)
    user.value = res.user
    hasUsers.value = true
    checked.value = true
    return res
  }

  async function logout() {
    try {
      await logoutAuth()
    } finally {
      user.value = null
      checked.value = true
    }
  }

  async function changePassword(payload) {
    return changePasswordAuth(payload)
  }

  function clearSession() {
    user.value = null
    checked.value = true
  }

  return {
    user,
    hasUsers,
    allowRegister,
    checked,
    loading,
    authenticated,
    isAdmin,
    displayLabel,
    fetchMe,
    ensureChecked,
    login,
    register,
    logout,
    changePassword,
    clearSession,
  }
})
