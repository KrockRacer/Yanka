import { useMemo } from 'react'
import { useAuth } from '../contexts/AuthContext'
import { createFirestoreConversationStore } from '../lib/conversations/firestoreStore'
import { localConversationStore } from '../lib/conversations/localStore'
import type { ConversationStore } from '../lib/conversations/types'

export function useConversationStore(): ConversationStore {
  const { user } = useAuth()
  const uid = user && !user.isAnonymous ? user.uid : undefined

  return useMemo(
    () => uid ? createFirestoreConversationStore(uid) : localConversationStore,
    [uid],
  )
}
