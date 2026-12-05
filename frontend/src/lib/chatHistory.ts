import type { Message, MessageRole } from './types'
import { SOURCE_SEPARATOR } from './knowledge.ts'

/** Server limits from backend/app/api/routes/chat.py (ChatRequest). */
export const MAX_HISTORY_MESSAGES = 20
export const MAX_MESSAGE_CHARS = 4000

const TRUNCATION_MARK = '…'

export type HistoryItem = {
  role: MessageRole
  content: string
}

/**
 * Cut text to the server limit without splitting a surrogate pair, so long
 * assistant answers do not turn every next request into HTTP 422.
 */
export function clampMessageContent(content: string, maxChars = MAX_MESSAGE_CHARS): string {
  if (content.length <= maxChars) return content

  let end = maxChars - TRUNCATION_MARK.length
  const code = content.charCodeAt(end - 1)
  if (code >= 0xd800 && code <= 0xdbff) end -= 1

  return `${content.slice(0, end).trimEnd()}${TRUNCATION_MARK}`
}

/** Last messages of a chat in the shape and size the chat API accepts. */
export function buildChatHistory(
  messages: readonly Message[],
  maxMessages = MAX_HISTORY_MESSAGES,
): HistoryItem[] {
  return messages
    .filter((message) => message.content.trim())
    .slice(-maxMessages)
    .map(({ role, content }) => ({
      role,
      content: clampMessageContent(
        (role === 'assistant' ? content.split(SOURCE_SEPARATOR, 1)[0] : content).trim(),
      ),
    }))
    .filter((message) => message.content)
}
