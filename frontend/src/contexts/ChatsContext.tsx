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
  clearLocalConversations,
  transferSelected,
  deferMigration,
  shouldOfferMigration,
} from '../lib/conversations/localStore'
import { toSummary, type Conversation, type ConversationSummary } from '../lib/types'

type SaveState = 'saving' | 'saved' | 'failed'

type ChatsContextValue = {
  conversations: ConversationSummary[]
  loading: boolean
  error: boolean
  refresh: () => Promise<void>
  getConversation: (id: string) => Promise<Conversation | null>
  saves: ReadonlyMap<string, SaveState>
  saveConversation: (conversation: Conversation) => Promise<boolean>
  retrySave: (id: string) => void
  clearGuestHistory: () => void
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
    user && !user.isAnonymous && shouldOfferMigration(user.uid) ? 'session' : null,
  )
  const requestRef = useRef(0)
  const [saves, setSaves] = useState<Map<string, SaveState>>(() => new Map())
  const drafts = useRef(new Map<string, Conversation>())
  const writes = useRef(new Map<string, Promise<boolean>>())
  const removing = useRef(new Set<string>())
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
      const merged = new Map(items.map(item => [item.id, item]))
      for (const [id, chat] of drafts.current) merged.set(id, toSummary(chat))
      setConversations(sortConversations([...merged.values()]))
      setError(false)
    } catch {
      if (requestRef.current !== requestId) return
      setConversations([...drafts.current.values()].map(toSummary))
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
    return drafts.current.get(id) ?? store.get(id)
  }, [store])

  const showSummary = useCallback((summary: ConversationSummary) => {
    setConversations(current => sortConversations([
      summary, ...current.filter(item => item.id !== summary.id),
    ]))
  }, [])

  const saveConversation = useCallback((conversation: Conversation) => {
    const { id } = conversation
    if (removing.current.has(id)) return Promise.resolve(false)
    drafts.current.set(id, conversation)
    showSummary(toSummary(conversation))
    setSaves(current => new Map(current).set(id, 'saving'))

    // Keep only the newest unsaved snapshot. One slow write must never
    // finish after the answer and replace it with an earlier question.
    const previous = writes.current.get(id)
    const write = async () => {
      if (previous) await previous
      if (drafts.current.get(id) !== conversation) return false
      try {
        const summary = await store.save(conversation)
        if (drafts.current.get(id) === conversation) {
          drafts.current.delete(id)
          if (summary) showSummary(summary)
          setSaves(current => new Map(current).set(id, 'saved'))
        }
        return true
      } catch {
        if (drafts.current.get(id) === conversation) {
          setSaves(current => new Map(current).set(id, 'failed'))
        }
        return false
      }
    }
    const task = write()
    writes.current.set(id, task)
    void task.then(() => {
      if (writes.current.get(id) === task) writes.current.delete(id)
    })
    return task
  }, [store, showSummary])

  const retrySave = useCallback((id: string) => {
    const chat = drafts.current.get(id)
    if (chat && !writes.current.has(id)) void saveConversation(chat)
  }, [saveConversation])

  const clearGuestHistory = useCallback(() => {
    clearLocalConversations()
    if (user && !user.isAnonymous) return
    drafts.current.clear()
    setSaves(new Map())
    void refresh()
  }, [refresh, user])

  const removeConversation = useCallback(async (id: string) => {
    if (removing.current.has(id)) return
    removing.current.add(id)
    try {
      await writes.current.get(id)
      await store.remove(id)
      drafts.current.delete(id)
      setSaves(current => {
        const next = new Map(current)
        next.delete(id)
        return next
      })
      setConversations(current => current.filter(item => item.id !== id))
    } catch (reason) {
      removing.current.delete(id)
      throw reason
    }
  }, [store])

  const migrateLocalConversations = useCallback(async (ids: ReadonlySet<string>) => {
    if (!user || user.isAnonymous || migrationRunning || !ids.size) return
    setMigrationRunning(true)
    try {
      await transferSelected(store, ids, legacyMigration, user.uid)
      setMigration(null)
    } finally {
      setMigrationRunning(false)
      await refresh()
    }
  }, [migrationRunning, refresh, store, user, legacyMigration])

  const dismissMigration = useCallback(() => {
    if (user && !user.isAnonymous && !legacyMigration) deferMigration(user.uid)
    setMigration(null)
  }, [user, legacyMigration])

  const value = useMemo<ChatsContextValue>(
    () => ({
      conversations,
      loading,
      error,
      refresh,
      getConversation,
      saves,
      saveConversation,
      retrySave,
      clearGuestHistory,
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
      saves,
      saveConversation,
      retrySave,
      clearGuestHistory,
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
