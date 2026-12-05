export type MessageRole = 'user' | 'assistant'

export type Message = {
  id: string
  role: MessageRole
  content: string
}

export type Conversation = {
  id: string
  title: string
  messages: Message[]
  createdAt: number
  updatedAt: number
}

export type SSEEvent = {
  event: string
  data: unknown
}

export type ChatErrorState = {
  kind:
    | 'api'
    | 'noStream'
    | 'badFormat'
    | 'streamEnded'
    | 'emptyAnswer'
    | 'serverFallback'
    | 'network'
    | 'unknown'
    | 'server'
    | 'timeout'
    | 'auth'
  status?: number
  code?: string
  detail?: string
  limit?: number
  retryAfter?: number
  phase?: 'firstEvent' | 'overall'
  auth?: 'network' | 'rateLimit' | 'other'
}

/** Chat metadata for lists (sidebar, history) without the message bodies. */
export type ConversationSummary = Omit<Conversation, 'messages'> & {
  messageCount: number
}

export function toSummary(conversation: Conversation): ConversationSummary {
  const { messages, ...rest } = conversation
  return { ...rest, messageCount: messages.length }
}
