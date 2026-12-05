import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { doc, getDoc, setDoc } from 'firebase/firestore'
import { firestore } from '../firebase'
import {
  applySettingsToDocument,
  loadSettings,
  normalizeSettings,
  saveSettingsLocal,
  type AppSettings,
} from '../lib/settings'
import { useAuth } from './AuthContext'

type SettingsContextValue = {
  settings: AppSettings
  updateSettings: (patch: Partial<AppSettings>) => void
  systemPrefersDark: boolean
  effectiveDark: boolean
}

const SettingsContext = createContext<SettingsContextValue | null>(null)

function settingsDoc(uid: string) {
  if (!firestore) return null
  return doc(firestore, 'users', uid, 'preferences', 'settings')
}

export function SettingsProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const [settings, setSettings] = useState<AppSettings>(loadSettings)
  const [systemPrefersDark, setSystemPrefersDark] = useState(() =>
    typeof window !== 'undefined' && window.matchMedia('(prefers-color-scheme: dark)').matches,
  )
  const settingsRef = useRef(settings)
  const revision = useRef(0)

  const effectiveDark =
    settings.theme === 'dark' || (settings.theme === 'system' && systemPrefersDark)

  useEffect(() => {
    saveSettingsLocal(settings)
    applySettingsToDocument(settings, effectiveDark)
  }, [settings, effectiveDark])

  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const handleChange = () => setSystemPrefersDark(media.matches)
    handleChange()
    media.addEventListener('change', handleChange)
    return () => media.removeEventListener('change', handleChange)
  }, [])

  useEffect(() => {
    if (!user || user.isAnonymous || !firestore) return undefined

    let cancelled = false
    const revisionAtRead = revision.current
    const reference = settingsDoc(user.uid)
    if (!reference) return undefined

    void getDoc(reference)
      .then((snapshot) => {
        if (cancelled || revision.current !== revisionAtRead) return
        if (snapshot.exists()) {
          const next = normalizeSettings(snapshot.data())
          settingsRef.current = next
          setSettings(next)
          return
        }

        return setDoc(reference, settingsRef.current, { merge: true })
      })
      .catch(() => undefined)

    return () => {
      cancelled = true
    }
  }, [user])

  const updateSettings = useCallback((patch: Partial<AppSettings>) => {
    const next = { ...settingsRef.current, ...patch }
    revision.current += 1
    settingsRef.current = next
    saveSettingsLocal(next)
    setSettings(next)

    const reference = user && !user.isAnonymous ? settingsDoc(user.uid) : null
    if (reference) void setDoc(reference, next).catch(() => undefined)
  }, [user])

  const value = useMemo<SettingsContextValue>(
    () => ({ settings, updateSettings, systemPrefersDark, effectiveDark }),
    [settings, updateSettings, systemPrefersDark, effectiveDark],
  )

  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>
}

export function useSettings(): SettingsContextValue {
  const context = useContext(SettingsContext)
  if (!context) throw new Error('useSettings must be used inside SettingsProvider')
  return context
}
