import {
  collection,
  doc,
  getDoc,
  getDocs,
  orderBy,
  query,
  writeBatch,
  type CollectionReference,
  type DocumentData,
  type DocumentReference,
  type Firestore,
  type WriteBatch,
} from 'firebase/firestore'
import { firestore } from '../../firebase'
import type { Conversation, ConversationSummary, Message } from '../types'
import {
  normalizeMessages,
  normalizeSummary,
  type ConversationStore,
} from './types'

/**
 * Layout (schema 2):
 *   users/{uid}/conversations/{chatId}                 title, createdAt, updatedAt, messageCount, schema
 *   users/{uid}/conversations/{chatId}/messages/{id}   role, content, index
 *
 * Schema 1 kept every message in a `messages` array on the chat document, which
 * hits the 1 MiB document limit and makes the chat list download every message.
 * Such documents are still read and are rewritten to schema 2 on the next save.
 */
export const CONVERSATION_SCHEMA = 2
const MAX_BATCH_WRITES = 450

type SavedMessage = { content: string; index: number; role: Message['role'] }

function messagesCollection(chat: DocumentReference): CollectionReference {
  return collection(chat, 'messages')
}

function chatMetadata(conversation: Conversation): DocumentData {
  return {
    title: conversation.title,
    createdAt: conversation.createdAt,
    updatedAt: conversation.updatedAt,
    messageCount: conversation.messages.length,
    schema: CONVERSATION_SCHEMA,
  }
}

function isLegacy(data: DocumentData): boolean {
  return Array.isArray(data.messages)
}

/** Commit writes in chunks below the Firestore batch limit; `last` goes into the final batch. */
async function commitInChunks(
  database: Firestore,
  writes: Array<(batch: WriteBatch) => void>,
  last?: (batch: WriteBatch) => void,
): Promise<void> {
  let batch = writeBatch(database)
  let count = 0

  for (const write of writes) {
    if (count >= MAX_BATCH_WRITES) {
      await batch.commit()
      batch = writeBatch(database)
      count = 0
    }
    write(batch)
    count += 1
  }

  if (last) last(batch)
  if (count > 0 || last) await batch.commit()
}

/** Delete a chat document together with its messages subcollection. */
export async function deleteConversationTree(
  database: Firestore,
  chat: DocumentReference,
): Promise<void> {
  const snapshot = await getDocs(messagesCollection(chat))
  await commitInChunks(
    database,
    snapshot.docs.map((item) => (batch: WriteBatch) => batch.delete(item.ref)),
    (batch) => batch.delete(chat),
  )
}

export function createFirestoreConversationStore(
  uid: string,
  db: Firestore | null = firestore,
): ConversationStore {
  if (!db) {
    throw new Error('Firestore is not configured')
  }

  const database = db
  const conversations = collection(database, 'users', uid, 'conversations')
  // What this tab knows is stored for each chat: lets save() write only new or
  // changed messages instead of the whole conversation.
  const saved = new Map<string, Map<string, SavedMessage>>()

  function remember(id: string, messages: Message[]): void {
    saved.set(
      id,
      new Map(messages.map((message, index) => [
        message.id,
        { content: message.content, index, role: message.role },
      ])),
    )
  }

  async function readMessages(chat: DocumentReference): Promise<Message[]> {
    const snapshot = await getDocs(query(messagesCollection(chat), orderBy('index')))
    return normalizeMessages(snapshot.docs.map((item) => ({ ...item.data(), id: item.id })))
  }

  async function knownMessages(chat: DocumentReference): Promise<Map<string, SavedMessage>> {
    const cached = saved.get(chat.id)
    if (cached) return cached

    const snapshot = await getDoc(chat)
    if (!snapshot.exists() || isLegacy(snapshot.data())) {
      // New chat, or a legacy one whose messages are not in the subcollection yet.
      const empty = new Map<string, SavedMessage>()
      saved.set(chat.id, empty)
      return empty
    }

    remember(chat.id, await readMessages(chat))
    return saved.get(chat.id)!
  }

  async function save(conversation: Conversation): Promise<void> {
    const chat = doc(conversations, conversation.id)
    const known = await knownMessages(chat)
    const messages = messagesCollection(chat)
    const nextIds = new Set(conversation.messages.map((message) => message.id))
    const writes: Array<(batch: WriteBatch) => void> = []

    conversation.messages.forEach((message, index) => {
      const previous = known.get(message.id)
      if (
        previous &&
        previous.content === message.content &&
        previous.index === index &&
        previous.role === message.role
      ) {
        return
      }

      writes.push((batch) => batch.set(doc(messages, message.id), {
        role: message.role,
        content: message.content,
        index,
      }))
    })

    for (const id of known.keys()) {
      if (!nextIds.has(id)) writes.push((batch) => batch.delete(doc(messages, id)))
    }

    // The chat document goes last: a reader never sees a messageCount whose
    // messages are not written yet. A full set also drops the legacy array.
    await commitInChunks(database, writes, (batch) => batch.set(chat, chatMetadata(conversation)))
    remember(conversation.id, conversation.messages)
  }

  return {
    async list(): Promise<ConversationSummary[]> {
      const snapshot = await getDocs(
        conversations,
      )

      return snapshot.docs.flatMap((item) => {
        const summary = normalizeSummary(item.id, item.data())
        return summary ? [summary] : []
      }).sort((a, b) => b.updatedAt - a.updatedAt)
    },

    async get(id) {
      const chat = doc(conversations, id)
      const snapshot = await getDoc(chat)
      if (!snapshot.exists()) return null

      const data = snapshot.data()
      const summary = normalizeSummary(snapshot.id, data)
      if (!summary) return null

      const { title, createdAt, updatedAt } = summary

      if (isLegacy(data)) {
        saved.set(id, new Map())
        return { id, title, createdAt, updatedAt, messages: normalizeMessages(data.messages) }
      }

      const messages = await readMessages(chat)
      remember(id, messages)
      return { id, title, createdAt, updatedAt, messages }
    },

    save,

    async remove(id) {
      await deleteConversationTree(database, doc(conversations, id))
      saved.delete(id)
    },
  }
}
