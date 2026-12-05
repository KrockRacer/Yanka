import assert from 'node:assert/strict'
import test from 'node:test'
import { buildChatHistory } from '../src/lib/chatHistory.ts'
import { parseServerErrorResponse, parseSSEBlock } from '../src/lib/sse.ts'

test('long assistant replies are trimmed for the API without changing the saved reply', () => {
  const content = 'а'.repeat(3998) + '🙂' + 'б'.repeat(100)
  const message = { id: 'reply', role: 'assistant', content }
  const [item] = buildChatHistory([message])
  assert.deepEqual(item, { role: 'assistant', content: 'а'.repeat(3998) + '…' })
  assert.equal(message.content, content)
})

test('chat requests include at most the 20 most recent nonempty history items', () => {
  const messages = Array.from({ length: 23 }, (_, index) => ({
    id: String(index),
    role: 'user',
    content: index === 22 ? '  ' : String(index),
  }))
  const history = buildChatHistory(messages)
  assert.equal(history.length, 20)
  assert.equal(history[0].content, '2')
  assert.equal(history.at(-1).content, '21')
})

test('SSE and HTTP errors preserve the server retry delay', () => {
  const block = 'event: error\ndata: {"code":"rate_limited","retry_after":15}'
  assert.deepEqual(parseSSEBlock(block), {
    event: 'error',
    data: { code: 'rate_limited', retry_after: 15 },
  })
  const error = parseServerErrorResponse(block)
  assert.equal(error.code, 'rate_limited')
  assert.equal(error.retryAfter, 15)
})
