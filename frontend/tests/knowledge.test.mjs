import assert from 'node:assert/strict'
import test from 'node:test'
import { buildChatHistory } from '../src/lib/chatHistory.ts'
import { knowledgeAppendix } from '../src/lib/knowledge.ts'

test('Education outcome is independent of fallback citations and preserves server numbering', () => {
  const fallback = knowledgeAppendix({
    education_status: 'no_results', answer_basis: 'retrieved_context',
    knowledge_status: 'found', knowledge_source: 'wikipedia',
    sources: [{ ...source, url: 'https://spoof.invalid/' }, source],
  }, 'be')
  assert.ok(fallback.includes('Навучальныя матэрыялы не знойдзены.'))
  assert.ok(fallback.includes('\\[2\\]'))
  assert.ok(!fallback.includes('\\[1\\]'))
  assert.ok(!fallback.includes('spoof.invalid'))
  assert.ok(!fallback.includes('ведаў Gemini'))
})

test('Education only displays messages for requested outcomes', () => {
  for (const language of ['be', 'ru', 'en']) {
    assert.equal(knowledgeAppendix({ education_status: 'not_requested' }, language), '')
    for (const education_status of ['disabled', 'unavailable', 'no_results']) {
      assert.ok(knowledgeAppendix({ education_status, answer_basis: 'model_knowledge' }, language).includes('Gemini'))
    }
  }
})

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

test('rules show a real paragraph and official card in every interface language', () => {
  const rule = {
    kind: 'language_rule',
    paragraph: 15,
    title: 'Закон № 420-З',
    rule_title: 'Нескладовае ў і у складовае',
    revision: '2008-07-23',
    url: 'https://etalonline.by/document/?regnum=h10800420',
    revision_url: 'https://libelli.narod.ru/misc/rules.htm',
  }
  for (const language of ['be', 'ru', 'en']) {
    const text = knowledgeAppendix({
      knowledge_source: 'language_rule',
      knowledge_status: 'found',
      sources: [rule, { ...rule, url: 'https://example.test' }],
    }, language)
    assert.ok(text.includes('§ 15'))
    assert.ok(text.includes(rule.url))
    assert.ok(!text.includes('example.test'))
    assert.ok(!text.includes('CC BY-SA'))
  }
})

test('school materials identify source type and distinguish printed and PDF pages', () => {
  const source = {
    kind: 'textbook', title: 'Беларуская мова', subject: 'belarusian_language', grade: 7,
    printed_page: 13, pdf_page: 15, paragraph: 2, year: 2020, author: 'Аўтар',
    url: 'https://edu.example.test/metadata',
  }
  const appendix = knowledgeAppendix({
    knowledge_status: 'found', knowledge_source: 'education',
    sources: [source, { ...source, url: 'https://adu.by/ru/' }],
  }, 'be')
  assert.ok(appendix.includes('Падручнік'))
  assert.ok(appendix.includes('7 клас'))
  assert.ok(appendix.includes('старонка 13'))
  assert.ok(appendix.includes('PDF 15'))
  assert.ok(appendix.includes('§ 2'))
  assert.ok(!appendix.includes('example.test'))
})
