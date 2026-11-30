/**
 * Global auth + user state via Zustand.
 * Import useAuth() from anywhere.
 */
import { create } from 'zustand'
import { getMe, login as apiLogin, register as apiRegister, logout as apiLogout } from '../api/client'

export const useAuth = create((set, get) => ({
  user: null,
  loading: true,   // true while hydrating from stored token
  error: null,

  // Called once on app mount
  async hydrate() {
    try {
      const user = await getMe()
      set({ user, loading: false })
    } catch {
      set({ user: null, loading: false })
    }
  },

  async login(email, password) {
    set({ error: null })
    try {
      await apiLogin(email, password)
      const user = await getMe()
      set({ user })
    } catch (e) {
      set({ error: e.message })
      throw e
    }
  },

  async register(email, password, displayName) {
    set({ error: null })
    try {
      await apiRegister(email, password, displayName)
      const user = await getMe()
      set({ user })
    } catch (e) {
      set({ error: e.message })
      throw e
    }
  },

  logout() {
    apiLogout()
    set({ user: null })
  },

  clearError() { set({ error: null }) },
}))
