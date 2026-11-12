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
