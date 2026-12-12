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
import { doc, getDocFromServer, setDoc } from 'firebase/firestore'
import { firestore } from '../firebase'
import {
  applySettingsToDocument,
  loadSettings,
  normalizeSettings,
  saveSettingsLocal,
  type AppSettings,
} from '../lib/settings'
import { useAuth } from './AuthContext'

type SyncState = 'local' | 'loading' | 'saving' | 'saved' | 'readError' | 'writeError'

type SettingsContextValue = {
  settingsSync: SyncState
  localError: boolean
  retrySettings: () => void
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
  const uid = user && !user.isAnonymous ? user.uid : null
  const revision = useRef(0)
  const pending = useRef<Partial<AppSettings>>({})
  const loadedFor = useRef<string | null>(null)
  const [sync, setSync] = useState<{ uid: string, state: SyncState } | null>(null)
  const [localError, setLocalError] = useState(false)
  const settingsSync = !uid ? 'local' : sync?.uid === uid ? sync.state : 'loading'

  const effectiveDark =
    settings.theme === 'dark' || (settings.theme === 'system' && systemPrefersDark)

  useEffect(() => {
    applySettingsToDocument(settings, effectiveDark)
  }, [settings, effectiveDark])

  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const handleChange = () => setSystemPrefersDark(media.matches)
    handleChange()
    media.addEventListener('change', handleChange)
    return () => media.removeEventListener('change', handleChange)
  }, [])

  const apply = useCallback((next: AppSettings) => {
    settingsRef.current = next
    setLocalError(!saveSettingsLocal(next))
    setSettings(next)
  }, [])

  const upload = useCallback(async (account: string) => {
    const current = ++revision.current
    const reference = settingsDoc(account)
    setSync({ uid: account, state: 'saving' })
    try {
      if (!reference) throw Error('Firestore unavailable')
      await setDoc(reference, settingsRef.current)
      if (current === revision.current) setSync({ uid: account, state: 'saved' })
    } catch {
      if (current === revision.current) setSync({ uid: account, state: 'writeError' })
    }
  }, [])

  const download = useCallback(async (account: string) => {
    const current = ++revision.current
    setSync({ uid: account, state: 'loading' })
    try {
      const reference = settingsDoc(account)
      if (!reference) throw Error('Firestore unavailable')
      const snapshot = await getDocFromServer(reference)
      if (current !== revision.current) return
      // Only overlay changes made here while this account was loading.
      const edits = pending.current
      pending.current = {}
      loadedFor.current = account
      if (snapshot.exists()) {
        apply({ ...normalizeSettings(snapshot.data()), ...edits })
        if (!Object.keys(edits).length) {
          setSync({ uid: account, state: 'saved' })
          return
        }
      }
      await upload(account)
    } catch {
      if (current === revision.current) setSync({ uid: account, state: 'readError' })
    }
  }, [apply, upload])

  useEffect(() => {
    loadedFor.current = null
    pending.current = {}
    const current = ++revision.current
    queueMicrotask(() => {
      if (current !== revision.current) return
      setLocalError(!saveSettingsLocal(settingsRef.current))
      if (uid) void download(uid)
      else setSync(null)
    })
    return () => { revision.current += 1 }
  }, [uid, download])

  const updateSettings = useCallback((patch: Partial<AppSettings>) => {
    apply({ ...settingsRef.current, ...patch })
    if (!uid) return
    if (loadedFor.current === uid) void upload(uid)
    else pending.current = { ...pending.current, ...patch }
  }, [apply, uid, upload])

  const retrySettings = useCallback(() => {
    if (localError) setLocalError(!saveSettingsLocal(settingsRef.current))
    if (uid && settingsSync === 'readError') void download(uid)
    if (uid && settingsSync === 'writeError') void upload(uid)
  }, [localError, settingsSync, uid, download, upload])

  const value = useMemo<SettingsContextValue>(
    () => ({ settings, updateSettings, systemPrefersDark, effectiveDark, settingsSync, localError, retrySettings }),
    [settings, updateSettings, systemPrefersDark, effectiveDark, settingsSync, localError, retrySettings],
  )

  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>
}

export function useSettings(): SettingsContextValue {
  const context = useContext(SettingsContext)
  if (!context) throw new Error('useSettings must be used inside SettingsProvider')
  return context
}
