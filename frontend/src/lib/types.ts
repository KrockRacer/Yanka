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
  status?: number
  detail?: string
  phase?: 'firstEvent' | 'overall'
}
