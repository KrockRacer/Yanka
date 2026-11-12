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
  hasLocalConversations,
  readLocalConversations,
} from '../lib/conversations/localStore'
import type { Conversation } from '../lib/types'

type ChatsContextValue = {
  conversations: Conversation[]
  loading: boolean
  error: boolean
  refresh: () => Promise<void>
  getConversation: (id: string) => Promise<Conversation | null>
  saveConversation: (conversation: Conversation) => Promise<void>
  removeConversation: (id: string) => Promise<void>
  migrationAvailable: boolean
  migrationRunning: boolean
  migrateLocalConversations: () => Promise<void>
  dismissMigration: () => void
}

const ChatsContext = createContext<ChatsContextValue | null>(null)

function migrationKey(uid: string): string {
  return `yanka.migration.v1.${uid}`
}

function hasMigrationFlag(uid: string): boolean {
  try {
    return localStorage.getItem(migrationKey(uid)) === 'done'
  } catch {
    return false
  }
}

function setMigrationFlag(uid: string): void {
  try {
    localStorage.setItem(migrationKey(uid), 'done')
  } catch {
    // The prompt can appear again if storage is unavailable.
  }
}

function sortConversations(conversations: Conversation[]): Conversation[] {
  return [...conversations].sort((a, b) => b.updatedAt - a.updatedAt)
}

export function ChatsProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const store = useConversationStore()
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [migrationRunning, setMigrationRunning] = useState(false)
  const [migrationDismissedUid, setMigrationDismissedUid] = useState<string | null>(null)
  const requestRef = useRef(0)
  const conversationsRef = useRef(conversations)
  const signedInUser = user && !user.isAnonymous ? user : null
  const migrationAvailable = Boolean(signedInUser) &&
    migrationDismissedUid !== signedInUser?.uid &&
    !hasMigrationFlag(signedInUser!.uid) &&
    hasLocalConversations()

  useEffect(() => {
    conversationsRef.current = conversations
  }, [conversations])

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
    const requestId = ++requestRef.current
    let cancelled = false

    void (async () => {
      try {
        const items = await store.list()
        if (cancelled || requestRef.current !== requestId) return
        setConversations(sortConversations(items))
        setError(false)
      } catch {
        if (cancelled || requestRef.current !== requestId) return
        setConversations([])
        setError(true)
      } finally {
        if (!cancelled && requestRef.current === requestId) setLoading(false)
      }
    })()

    return () => {
      cancelled = true
    }
  }, [store])

  const getConversation = useCallback(async (id: string) => {
    const existing = conversationsRef.current.find((conversation) => conversation.id === id)
    if (existing) return existing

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
        conversation,
        ...current.filter((item) => item.id !== conversation.id),
      ]),
    )
  }, [store])

  const removeConversation = useCallback(async (id: string) => {
    await store.remove(id)
    setConversations((current) => current.filter((item) => item.id !== id))
  }, [store])

  const migrateLocalConversations = useCallback(async () => {
    if (!user || user.isAnonymous || migrationRunning) return

    setMigrationRunning(true)

    try {
      const localChats = readLocalConversations()

      for (const conversation of localChats) {
        await store.save(conversation)
      }

      clearLocalConversations()
      setMigrationFlag(user.uid)
      setMigrationDismissedUid(user.uid)
      await refresh()
    } finally {
      setMigrationRunning(false)
    }
  }, [migrationRunning, refresh, store, user])

  const dismissMigration = useCallback(() => {
    if (!user || user.isAnonymous) return
    setMigrationFlag(user.uid)
    setMigrationDismissedUid(user.uid)
  }, [user])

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
