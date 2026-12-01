/**
 * Global UI state — theme, active screen, etc.
 */
import { create } from 'zustand'

function getInitialTheme() {
  try {
    const stored = localStorage.getItem('mh_theme')
    if (stored) return stored
  } catch {}
  return 'system'
}

export const useApp = create((set, get) => ({
  theme: getInitialTheme(),  // 'light' | 'dark' | 'system'

  setTheme(theme) {
    try { localStorage.setItem('mh_theme', theme) } catch {}
    set({ theme })
    const root = document.documentElement
    if (theme === 'dark')  root.setAttribute('data-theme', 'dark')
    else if (theme === 'light') root.setAttribute('data-theme', 'light')
    else root.removeAttribute('data-theme')
  },

  toggleTheme() {
    const { theme, setTheme } = get()
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
  },
}))
