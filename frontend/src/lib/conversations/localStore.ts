import { toSummary, type Conversation } from '../types.ts'
import { generateId } from '../ids.ts'
import { normalizeConversation, type ConversationStore } from './types.ts'

const LEGACY_KEY = 'yanka.conversations.v1'
const SESSION_KEY = 'yanka.guest.tab.v2'

function normalize(value: unknown): Conversation[] {
  if (!Array.isArray(value)) return []
  const chats = new Map<string, Conversation>()
  for (const item of value) {
    if (!item || typeof item.id !== 'string' || !item.id) continue
    const conversation = normalizeConversation(item.id, item)
    if (conversation) chats.set(item.id, conversation)
  }
  return [...chats.values()].sort((a, b) => b.updatedAt - a.updatedAt)
}

// Old browser-wide history is available only through the explicit archive action.
export function readLegacyArchive(): Conversation[] {
  return normalize(JSON.parse(localStorage.getItem(LEGACY_KEY) ?? '[]'))
}

export function clearLegacyArchive() {
  localStorage.removeItem(LEGACY_KEY)
}

type Session = { owner: string | null, chats: Conversation[], remember: boolean }
function emptySession(): Session {
  return { owner: null, chats: [], remember: false }
}

function restore(): Session {
  try {
    const raw = JSON.parse(sessionStorage.getItem(SESSION_KEY) ?? 'null')
    if (raw?.remember === true && (raw.owner === null || typeof raw.owner === 'string')) {
      return { owner: raw.owner, chats: normalize(raw.chats), remember: true }
    }
  } catch {
    // No disk access is required for a private session.
  }
  return emptySession()
}

let session = restore()
export function rememberGuestChats() { return session.remember }

export function setRememberGuestChats(enabled: boolean) {
  if (enabled) sessionStorage.setItem(SESSION_KEY, JSON.stringify({ ...session, remember: true }))
  else sessionStorage.removeItem(SESSION_KEY)
  session.remember = enabled
}

function persist(chats: Conversation[]) {
  session.chats = chats
  if (session.remember) setRememberGuestChats(true)
}

export function clearLocalConversations() {
  const { remember: saved, owner } = session
  if (saved) sessionStorage.removeItem(SESSION_KEY)
  session = { ...emptySession(), owner }
}

export function bindGuestSession(user: { uid: string, isAnonymous: boolean } | null) {
  const owner = user ? (user.isAnonymous ? 'guest:' : 'account:') + user.uid : null
  const previous = session.owner
  const signingIn = previous?.startsWith('guest:') && owner?.startsWith('account:')
  const changed = Boolean(previous && previous !== owner && !signingIn)
  if (changed) {
    try {
      clearLocalConversations()
    } finally {
      session = emptySession()
    }
  }
  session.owner = owner
  if (session.remember) {
    try {
      setRememberGuestChats(true)
    } catch {
      // The write queue reports storage errors. Keep the current chat mounted
      // when the first anonymous sign-in coincides with a full tab store.
    }
  }
  return changed
}

export function readLocalConversations() {
  return [...session.chats].sort((a, b) => b.updatedAt - a.updatedAt)
}

export function hasLocalConversations() { return session.chats.length > 0 }

export const localConversationStore: ConversationStore = {
  async list() { return readLocalConversations().map(toSummary) },
  async get(id) { return session.chats.find(item => item.id === id) ?? null },
  async save(chat) {
    persist([...session.chats.filter(item => item.id !== chat.id), chat])
  },
  async remove(id) {
    const chats = session.chats.filter(item => item.id !== id)
    if (session.remember) sessionStorage.setItem(SESSION_KEY, JSON.stringify({ ...session, chats }))
    session.chats = chats
  },
}

// Preserve generated IDs for retries of an interrupted multi-batch transfer.
const transfers = new WeakMap<ConversationStore, Map<string, Conversation>>()

export async function transferSelected(
  destination: ConversationStore,
  ids: ReadonlySet<string>,
  legacy: boolean,
) {
  const start = session
  const pending = transfers.get(destination) ?? new Map<string, Conversation>()
  transfers.set(destination, pending)
  const source = legacy ? readLegacyArchive() : readLocalConversations()
  for (const chat of source) {
    if (!ids.has(chat.id) || start !== session) continue
    // Never let an imported path replace an existing cloud conversation.
    const key = JSON.stringify([legacy, chat.id, chat.updatedAt, chat.messages.length])
    const copy = pending.get(key) ?? {
      ...chat, id: generateId(),
      messages: chat.messages.map(message => ({ ...message, id: generateId() })),
    }
    pending.set(key, copy)
    await destination.save(copy)
    if (!legacy && start === session) await localConversationStore.remove(chat.id)
    pending.delete(key)
  }
}
