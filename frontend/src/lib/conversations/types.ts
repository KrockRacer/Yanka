import { generateId } from '../ids.ts'
import type { Conversation, ConversationSummary, Message } from '../types'

export type ConversationStore = {
  /** Chat list for the sidebar and history, newest first, without message bodies. */
  list: () => Promise<ConversationSummary[]>
  get: (id: string) => Promise<Conversation | null>
  save: (conversation: Conversation) => Promise<ConversationSummary | void>
  remove: (id: string) => Promise<void>
}

const DEFAULT_TITLES = ['Новы чат', 'Новый чат', 'New chat']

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

function normalizeTitle(value: unknown): string {
  const title = typeof value === 'string' ? value : ''
  return DEFAULT_TITLES.includes(title) ? '' : title
}

/**
 * Chat metadata from a stored document. Understands both the current layout
 * (`messageCount`) and the legacy one with an inline `messages` array.
 */
export function normalizeSummary(id: string, value: unknown): ConversationSummary | null {
  if (!value || typeof value !== 'object') return null

  const record = value as Record<string, unknown>
  const updatedAt = normalizeTimestamp(record.updatedAt, Date.now())
  const createdAt = normalizeTimestamp(record.createdAt, updatedAt)
  const messageCount = Array.isArray(record.messages)
    ? normalizeMessages(record.messages).length
    : typeof record.messageCount === 'number' && Number.isFinite(record.messageCount)
      ? Math.max(0, Math.floor(record.messageCount))
      : 0

  return { id, title: normalizeTitle(record.title), createdAt, updatedAt, messageCount }
}

export function normalizeConversation(id: string, value: unknown): Conversation | null {
  const summary = normalizeSummary(id, value)
  if (!summary || !value || typeof value !== 'object') return null

  const { title, createdAt, updatedAt } = summary
  const messages = normalizeMessages('messages' in value ? value.messages : [])

  return { id, title, messages, createdAt, updatedAt }
}
