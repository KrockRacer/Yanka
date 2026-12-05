import { toSummary, type Conversation } from '../types'
import {
  normalizeConversation,
  type ConversationStore,
} from './types'

export const LOCAL_CONVERSATIONS_KEY = 'yanka.conversations.v1'

function readRaw(): Conversation[] {
  try {
    const raw = localStorage.getItem(LOCAL_CONVERSATIONS_KEY)
    if (!raw) return []

    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []

    return parsed.flatMap((item) => {
      if (!item || typeof item !== 'object' || !('id' in item) || typeof item.id !== 'string') {
        return []
      }
      const conversation = normalizeConversation(item.id, item)
      return conversation ? [conversation] : []
    })
  } catch {
    return []
  }
}

function persist(conversations: Conversation[]): void {
  try {
    localStorage.setItem(LOCAL_CONVERSATIONS_KEY, JSON.stringify(conversations))
  } catch {
    // Keep in-memory state when local storage is full or unavailable.
  }
}

export function readLocalConversations(): Conversation[] {
  return readRaw().sort((a, b) => b.updatedAt - a.updatedAt)
}

export function hasLocalConversations(): boolean {
  return readRaw().length > 0
}

export function clearLocalConversations(): void {
  try {
    localStorage.removeItem(LOCAL_CONVERSATIONS_KEY)
  } catch {
    // Nothing to clear when storage is unavailable.
  }
}

export const localConversationStore: ConversationStore = {
  async list() {
    return readLocalConversations().map(toSummary)
  },

  async get(id) {
    return readRaw().find((conversation) => conversation.id === id) ?? null
  },

  async save(conversation) {
    const conversations = readRaw().filter((item) => item.id !== conversation.id)
    conversations.push(conversation)
    persist(conversations)
  },

  async remove(id) {
    persist(readRaw().filter((conversation) => conversation.id !== id))
  },
}
