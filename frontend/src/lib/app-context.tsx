import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api } from './api'
import { configureTTS, type Accent } from './tts'

interface AppSettings {
  theme: 'light' | 'dark' | 'system'
  accent: Accent
  ttsMode: string
  onboardingCompleted: boolean
  apiKeySet: boolean
  capabilities: Record<string, any>
}

const Ctx = createContext<{ settings: AppSettings | null; refresh: () => Promise<void>; setTheme: (t: AppSettings['theme']) => void }>({
  settings: null,
  refresh: async () => {},
  setTheme: () => {},
})

function applyTheme(t: string) {
  const dark = t === 'dark' || (t === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.classList.toggle('dark', dark)
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<AppSettings | null>(null)

  const refresh = useCallback(async () => {
    const [s, status] = await Promise.all([api.get('/api/settings'), api.get('/api/status')])
    const next: AppSettings = {
      theme: s.preferences.theme || 'system',
      accent: s.preferences.reference_accent,
      ttsMode: s.modes.tts_mode,
      onboardingCompleted: status.onboarding_completed,
      apiKeySet: status.config.api_key_set,
      capabilities: status.capabilities,
    }
    configureTTS(next.ttsMode, next.accent)
    applyTheme(next.theme)
    localStorage.setItem('f90-theme', next.theme) // cosmetic cache only, to avoid a theme flash
    setSettings(next)
  }, [])

  useEffect(() => {
    applyTheme(localStorage.getItem('f90-theme') || 'system')
    refresh().catch(() => setSettings(null))
  }, [refresh])

  const setTheme = (t: AppSettings['theme']) => {
    applyTheme(t)
    localStorage.setItem('f90-theme', t)
    setSettings((s) => (s ? { ...s, theme: t } : s))
    void api.put('/api/settings/preferences', { theme: t })
  }

  return <Ctx.Provider value={{ settings, refresh, setTheme }}>{children}</Ctx.Provider>
}

export const useApp = () => useContext(Ctx)
