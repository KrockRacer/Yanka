import { useMemo } from 'react'
import { useAuth } from '../contexts/AuthContext'
import { createFirestoreConversationStore } from '../lib/conversations/firestoreStore'
import { localConversationStore } from '../lib/conversations/localStore'
import type { ConversationStore } from '../lib/conversations/types'

export function useConversationStore(): ConversationStore {
  const { user } = useAuth()

  return useMemo(
    () => (user && !user.isAnonymous
      ? createFirestoreConversationStore(user.uid)
      : localConversationStore),
    [user],
  )
}
