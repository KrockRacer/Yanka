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
import { useAuth } from './AuthContext'
import { useConversationStore } from '../hooks/useConversationStore'
import {
  transferSelected,
  hasLocalConversations,
} from '../lib/conversations/localStore'
import { toSummary, type Conversation, type ConversationSummary } from '../lib/types'

type ChatsContextValue = {
  conversations: ConversationSummary[]
  loading: boolean
  error: boolean
  refresh: () => Promise<void>
  getConversation: (id: string) => Promise<Conversation | null>
  saveConversation: (conversation: Conversation) => Promise<void>
  removeConversation: (id: string) => Promise<void>
  migrationAvailable: boolean
  migrationRunning: boolean
  legacyMigration: boolean
  showMigration: (legacy: boolean) => void
  migrateLocalConversations: (ids: ReadonlySet<string>) => Promise<void>
  dismissMigration: () => void
}

const ChatsContext = createContext<ChatsContextValue | null>(null)

function sortConversations(conversations: ConversationSummary[]): ConversationSummary[] {
  return [...conversations].sort((a, b) => b.updatedAt - a.updatedAt)
}

export function ChatsProvider({ children }: { children: ReactNode }) {
  const { user, loading, guestSession } = useAuth()
  const store = useConversationStore()
  if (loading) return null
  return <StoreChatsProvider key={user?.isAnonymous !== false ? `guest:${guestSession}` : `account:${user.uid}`} store={store}>{children}</StoreChatsProvider>
}

function StoreChatsProvider({ children, store }: {
  children: ReactNode
  store: ReturnType<typeof useConversationStore>
}) {
  const { user } = useAuth()
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [migrationRunning, setMigrationRunning] = useState(false)
  const [migration, setMigration] = useState<'session' | 'legacy' | null>(() =>
    user && !user.isAnonymous && hasLocalConversations() ? 'session' : null,
  )
  const requestRef = useRef(0)
  const migrationAvailable = !!user && !user.isAnonymous && migration !== null
  const legacyMigration = migration === 'legacy'
  const showMigration = useCallback((legacy: boolean) => {
    setMigration(legacy ? 'legacy' : 'session')
  }, [])

  const refresh = useCallback(async () => {
    const requestId = ++requestRef.current
    setLoading(true)

    try {
      const items = await store.list()
      if (requestRef.current !== requestId) return
      setConversations(sortConversations(items))
      setError(false)
    } catch {
      if (requestRef.current !== requestId) return
      setConversations([])
      setError(true)
    } finally {
      if (requestRef.current === requestId) setLoading(false)
    }
  }, [store])

  useEffect(() => {
    let active = true
    queueMicrotask(() => {
      if (active) void refresh()
    })

    return () => {
      active = false
      requestRef.current += 1
    }
  }, [refresh])

  const getConversation = useCallback(async (id: string) => {
    try {
      return await store.get(id)
    } catch {
      return null
    }
  }, [store])

  const saveConversation = useCallback(async (conversation: Conversation) => {
    await store.save(conversation)
    setConversations((current) =>
      sortConversations([
        toSummary(conversation),
        ...current.filter((item) => item.id !== conversation.id),
      ]),
    )
  }, [store])

  const removeConversation = useCallback(async (id: string) => {
    await store.remove(id)
    setConversations((current) => current.filter((item) => item.id !== id))
  }, [store])

  const migrateLocalConversations = useCallback(async (ids: ReadonlySet<string>) => {
    if (!user || user.isAnonymous || migrationRunning || !ids.size) return
    setMigrationRunning(true)
    try {
      await transferSelected(store, ids, legacyMigration)
      setMigration(null)
    } finally {
      setMigrationRunning(false)
      await refresh()
    }
  }, [migrationRunning, refresh, store, user, legacyMigration])

  const dismissMigration = useCallback(() => setMigration(null), [])

  const value = useMemo<ChatsContextValue>(
    () => ({
      conversations,
      loading,
      error,
      refresh,
      getConversation,
      saveConversation,
      removeConversation,
      migrationAvailable,
      legacyMigration,
      showMigration,
      migrationRunning,
      migrateLocalConversations,
      dismissMigration,
    }),
    [
      conversations,
      loading,
      error,
      refresh,
      getConversation,
      saveConversation,
      removeConversation,
      migrationAvailable,
      legacyMigration,
      showMigration,
      migrationRunning,
      migrateLocalConversations,
      dismissMigration,
    ],
  )

  return <ChatsContext.Provider value={value}>{children}</ChatsContext.Provider>
}

export function useChats(): ChatsContextValue {
  const context = useContext(ChatsContext)
  if (!context) throw new Error('useChats must be used inside ChatsProvider')
  return context
}
