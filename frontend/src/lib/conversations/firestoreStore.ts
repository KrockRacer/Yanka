import { collection, deleteDoc, doc, getDoc, getDocs, setDoc } from 'firebase/firestore'
import { firestore } from '../../firebase'
import {
  normalizeConversation,
  type ConversationStore,
} from './types'

export function createFirestoreConversationStore(uid: string): ConversationStore {
  if (!firestore) {
    throw new Error('Firestore is not configured')
  }

  const database = firestore
  const conversations = collection(database, 'users', uid, 'conversations')

  return {
    async list() {
      const snapshot = await getDocs(conversations)
      return snapshot.docs
        .flatMap((item) => {
          const conversation = normalizeConversation(item.id, item.data())
          return conversation ? [conversation] : []
        })
        .sort((a, b) => b.updatedAt - a.updatedAt)
    },

    async get(id) {
      const snapshot = await getDoc(doc(conversations, id))
      if (!snapshot.exists()) return null
      return normalizeConversation(snapshot.id, snapshot.data())
    },

    async save(conversation) {
      await setDoc(doc(conversations, conversation.id), {
        title: conversation.title,
        messages: conversation.messages,
        createdAt: conversation.createdAt,
        updatedAt: conversation.updatedAt,
      })
    },

    async remove(id) {
      await deleteDoc(doc(conversations, id))
    },
  }
}
