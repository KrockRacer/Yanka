import { generateId } from '../ids'
import type { Conversation, Message } from '../types'

export type ConversationStore = {
  list: () => Promise<Conversation[]>
  get: (id: string) => Promise<Conversation | null>
  save: (conversation: Conversation) => Promise<void>
  remove: (id: string) => Promise<void>
}

export function normalizeMessages(value: unknown): Message[] {
  if (!Array.isArray(value)) return []

  const seenIds = new Set<string>()

  return value.flatMap((item) => {
    if (!item || typeof item !== 'object') return []
    const role = 'role' in item ? item.role : undefined
    const content = 'content' in item ? item.content : undefined

    if ((role !== 'user' && role !== 'assistant') || typeof content !== 'string') return []

    const rawId = 'id' in item && typeof item.id === 'string' ? item.id : ''
    const id = rawId && !seenIds.has(rawId) ? rawId : generateId()
    seenIds.add(id)

    return [{ id, role, content }]
  })
}

export function normalizeTimestamp(value: unknown, fallback: number): number {
  if (typeof value === 'number' && Number.isFinite(value)) return value
  if (
    value &&
    typeof value === 'object' &&
    'toMillis' in value &&
    typeof value.toMillis === 'function'
  ) {
    return value.toMillis()
  }
  return fallback
}

export function normalizeConversation(id: string, value: unknown): Conversation | null {
  if (!value || typeof value !== 'object') return null

  const messages = normalizeMessages('messages' in value ? value.messages : [])
  const now = Date.now()
  const updatedAt = normalizeTimestamp('updatedAt' in value ? value.updatedAt : undefined, now)
  const createdAt = normalizeTimestamp('createdAt' in value ? value.createdAt : undefined, updatedAt)
  const rawTitle = 'title' in value && typeof value.title === 'string' ? value.title : ''
  const title = ['Новы чат', 'Новый чат', 'New chat'].includes(rawTitle) ? '' : rawTitle

  return {
    id,
    title,
    messages,
    createdAt,
    updatedAt,
  }
}
