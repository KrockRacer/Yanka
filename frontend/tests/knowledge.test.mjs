import assert from 'node:assert/strict'
import test from 'node:test'
import { buildChatHistory } from '../src/lib/chatHistory.ts'
import { knowledgeAppendix } from '../src/lib/knowledge.ts'

const source = {
  title: 'Францыск Скарына',
  url: 'https://be.wikipedia.org/w/index.php?curid=12',
  revision_url: 'https://be.wikipedia.org/w/index.php?oldid=34',
  updated_at: '2025-01-02T03:04:05Z',
  license_url: 'https://creativecommons.org/licenses/by-sa/4.0/',
}

test('only server-shaped article and revision URLs are added to the answer', () => {
  const appendix = knowledgeAppendix({
    knowledge_status: 'found',
    sources: [source, { ...source, url: 'https://be.wikipedia.org.example.test/' }],
  }, 'be')
  assert.ok(appendix.includes(source.title))
  assert.ok(appendix.includes(source.revision_url))
  assert.ok(!appendix.includes('example.test'))
})

test('an appended retrieval result stays in the saved message but is excluded from model history', () => {
  const content = 'Адказ' + knowledgeAppendix({ knowledge_status: 'unavailable' }, 'be')
  assert.ok(content.includes('недаступная'))
  assert.deepEqual(buildChatHistory([{ id: 'm', role: 'assistant', content }]), [
    { role: 'assistant', content: 'Адказ' },
  ])
})
