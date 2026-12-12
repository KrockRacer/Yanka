import {
  collection,
  doc,
  getDocFromServer,
  getDocsFromServer,
  limit,
  orderBy,
  query,
  runTransaction,
  writeBatch,
  type DocumentData,
  type DocumentReference,
  type Firestore,
  type Transaction,
} from 'firebase/firestore'
import { firestore } from '../../firebase'
import type { Conversation, ConversationSummary, Message } from '../types'
import { normalizeMessages, normalizeSummary, type ConversationStore } from './types'

export const CONVERSATION_SCHEMA = 3
const BATCH_SIZE = 400

type KnownChat = {
  revision: number
  messages: Map<string, Message>
  repair: boolean
}

function remember(messages: Message[], revision: number, repair = false): KnownChat {
  return { revision, repair, messages: new Map(messages.map(message => [message.id, message])) }
}

function sameMessage(a: Message, b: Message) {
  return a.role === b.role && a.content === b.content
}

// Rules can reject the stale revision before the SDK gets its usual
// transaction conflict. Retry only when a fresh read confirms a newer version.
async function updateChat<T>(
  db: Firestore,
  chat: DocumentReference,
  write: (tx: Transaction, current: DocumentData | undefined) => Promise<T>,
): Promise<T> {
  for (let attempt = 0; ; attempt++) {
    let observed: number | undefined
    try {
      return await runTransaction(db, async tx => {
        const current = (await tx.get(chat)).data()
        observed = current?.revision ?? 0
        return write(tx, current)
      })
    } catch (error) {
      if (attempt >= 3 || observed === undefined || !(error instanceof Error) ||
          !('code' in error) || error.code !== 'permission-denied') throw error
      const latest = (await getDocFromServer(chat)).data()
      if (!latest || latest.revision === observed) throw error
    }
  }
}

// Hide the conversation before clearing its children. The final marker contains
// no title or content and prevents a delayed first write from creating it again.
async function finishDeletion(db: Firestore, chat: DocumentReference) {
  const page = query(collection(chat, 'messages'), limit(BATCH_SIZE))
  while (true) {
    const snapshot = await getDocsFromServer(page)
    if (snapshot.empty) break
    const batch = writeBatch(db)
    for (const message of snapshot.docs) batch.delete(message.ref)
    await batch.commit()
  }
  await updateChat(db, chat, async (tx, current) => {
    if (current?.status === 'deleting') {
      tx.update(chat, { status: 'deleted', revision: current.revision + 1 })
    }
  })
}

export async function deleteConversationTree(database: Firestore, chat: DocumentReference) {
  const pending = await updateChat(database, chat, async (tx, current) => {
    if (current?.status === 'deleted') return false
    if (current?.status !== 'deleting') {
      tx.set(chat, {
        schema: CONVERSATION_SCHEMA, status: 'deleting', revision: (current?.revision ?? 0) + 1,
      })
    }
    return true
  })
  if (pending) await finishDeletion(database, chat)
}

// Cap both write count and message bytes for long imports. A legacy inline
// array is already bounded by the size of one Firestore document.
function* chunks(messages: Message[]) {
  const encoder = new TextEncoder()
  let group: Message[] = []
  let size = 0
  for (const message of messages) {
    const length = encoder.encode(message.content).length
    if (group.length >= BATCH_SIZE || size + length > 4_000_000) {
      yield group
      group = []
      size = 0
    }
    group.push(message)
    size += length
  }
  if (group.length || !messages.length) yield group
}

export function createFirestoreConversationStore(
  uid: string,
  db: Firestore | null = firestore,
): ConversationStore {
  if (!db) throw new Error('Firestore is not configured')
  const database = db
  const conversations = collection(database, 'users', uid, 'conversations')
  const known = new Map<string, KnownChat>()
  // A commit can reach Firestore even when its acknowledgement is lost.
  const attemptedCreates = new Set<string>()

  async function get(id: string): Promise<Conversation | null> {
    const chat = doc(conversations, id)
    // The parent and its subcollection are separate reads. Retry a snapshot
    // spanning a concurrent commit instead of presenting a partial history.
    for (let attempt = 0; attempt < 3; attempt++) {
      const data = (await getDocFromServer(chat)).data()
      if (!data || (data.status && data.status !== 'active')) return null
      const summary = normalizeSummary(id, data)
      if (!summary) throw new Error('Invalid conversation')
      const revision = data.revision ?? 0
      let messages: Message[]
      let repair: boolean
      if (Array.isArray(data.messages)) {
        messages = normalizeMessages(data.messages)
        repair = true
      } else {
        const snapshot = await getDocsFromServer(query(collection(chat, 'messages'), orderBy('index')))
        const latest = (await getDocFromServer(chat)).data()
        if (!latest || (latest.status && latest.status !== 'active')) return null
        if ((latest.revision ?? 0) !== revision) continue
        messages = normalizeMessages(snapshot.docs.map(item => ({ ...item.data(), id: item.id })))
        if (messages.length !== snapshot.size) throw new Error('Invalid messages')
        repair = messages.length !== summary.messageCount ||
          snapshot.docs.some((item, index) => item.get('index') !== index)
        if (repair && data.schema === CONVERSATION_SCHEMA) throw new Error('Incomplete history')
      }
      known.set(id, remember(messages, revision, repair))
      const { title, createdAt, updatedAt } = summary
      return { id, title, createdAt, updatedAt, messages }
    }
    throw new Error('Conversation changed during read')
  }

  async function save(conversation: Conversation): Promise<ConversationSummary> {
    const { id, title, createdAt, updatedAt, messages } = conversation
    const chat = doc(conversations, id)
    const previous = known.get(id)
    const additions = messages.filter(message => {
      const stored = previous?.messages.get(message.id)
      if (stored && !sameMessage(stored, message)) throw new Error('Message changed')
      return !stored
    })
    let summary: ConversationSummary = { id, title, createdAt, updatedAt, messageCount: 0 }
    for (const group of chunks(additions)) {
      const base = known.get(id)
      const result = await updateChat(database, chat, async (tx, current) => {
        if ((!current && base) || (current?.status && current.status !== 'active')) {
          throw new Error('Conversation deleted')
        }
        const revision = current?.revision ?? 0
        const remote = current && normalizeSummary(id, current)
        const repair = base?.repair && revision === base.revision
        if (!current) attemptedCreates.add(id)
        if (current && !base && (!attemptedCreates.has(id) || remote?.createdAt !== createdAt)) {
          throw new Error('Conversation already exists')
        }
        let count = remote?.messageCount ?? 0
        const writes: Message[] = []
        if (repair) {
          // Reindex old duplicate positions and migrate inline messages atomically.
          count = 0
          writes.push(...base.messages.values())
        }
        for (const message of group) {
          if (current && revision !== base?.revision) {
            const existing = (await tx.get(doc(chat, 'messages', message.id))).data()
            if (existing) {
              if (existing.role !== message.role || existing.content !== message.content) {
                throw new Error('Conflicting message')
              }
              continue
            }
          }
          writes.push(message)
        }
        for (const message of writes) {
          tx.set(doc(chat, 'messages', message.id), {
            role: message.role, content: message.content, index: count++,
          })
        }
        const metadata = {
          title: remote?.title || title, createdAt: remote?.createdAt ?? createdAt,
          updatedAt: Math.max(updatedAt, remote?.updatedAt ?? 0), messageCount: count,
        }
        tx.set(chat, {
          ...metadata, schema: CONVERSATION_SCHEMA, status: 'active', revision: revision + 1,
        })
        return { summary: { id, ...metadata }, revision: revision + 1 }
      })
      attemptedCreates.delete(id)
      const committed = base?.messages ?? new Map<string, Message>()
      for (const message of group) committed.set(message.id, message)
      known.set(id, { messages: committed, revision: result.revision, repair: false })
      summary = result.summary
    }
    return summary
  }

  return {
    async list() {
      const snapshot = await getDocsFromServer(conversations)
      const summaries: ConversationSummary[] = []
      for (const item of snapshot.docs) {
        const data = item.data()
        if (data.status === 'deleting') await finishDeletion(database, item.ref)
        if (data.status && data.status !== 'active') continue
        const summary = normalizeSummary(item.id, data)
        if (summary) summaries.push(summary)
      }
      return summaries.sort((a, b) => b.updatedAt - a.updatedAt)
    },
    get,
    save,
    async remove(id) {
      await deleteConversationTree(database, doc(conversations, id))
      attemptedCreates.delete(id)
      known.delete(id)
    },
  }
}
