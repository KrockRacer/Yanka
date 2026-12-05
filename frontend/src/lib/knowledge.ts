import type { Language } from '../i18n'

export const SOURCE_SEPARATOR = '\n\n<!-- yanka-knowledge -->\n'

const labels = {
  be: {
    searching: 'Шукаю ў Беларускай Вікіпедыі…',
    heading: 'Матэрыялы, перададзеныя мадэлі',
    revision: 'Рэдакцыя',
    empty: 'Пошук не знайшоў прыдатных матэрыялаў.',
    unavailable: 'Беларуская Вікіпедыя цяпер недаступная для пошуку.',
  },
  ru: {
    searching: 'Ищу в Белорусской Википедии…',
    heading: 'Материалы, переданные модели',
    revision: 'Редакция',
    empty: 'Поиск не нашёл подходящих материалов.',
    unavailable: 'Поиск в Белорусской Википедии сейчас недоступен.',
  },
  en: {
    searching: 'Searching Belarusian Wikipedia…',
    heading: 'Materials supplied to the model',
    revision: 'Revision',
    empty: 'The search found no relevant materials.',
    unavailable: 'Belarusian Wikipedia search is currently unavailable.',
  },
}

export function knowledgeLabels(language: Language) {
  return labels[language]
}

const ARTICLE_LINK = /^https:\/\/be\.wikipedia\.org\/w\/index\.php\?curid=[1-9][0-9]*$/
const REVISION_LINK = /^https:\/\/be\.wikipedia\.org\/w\/index\.php\?oldid=[1-9][0-9]*$/
const LICENSE = 'https://creativecommons.org/licenses/by-sa/4.0/'

export function knowledgeAppendix(data: unknown, language: Language): string {
  if (!data || typeof data !== 'object') return ''
  const record = data as Record<string, unknown>
  const text = knowledgeLabels(language)
  if (record.knowledge_status === 'unavailable') return SOURCE_SEPARATOR + text.unavailable
  if (record.knowledge_status === 'no_results') return SOURCE_SEPARATOR + text.empty
  if (record.knowledge_status !== 'found' || !Array.isArray(record.sources)) return ''

  const links = record.sources.slice(0, 4).flatMap((source: unknown, index) => {
    if (!source || typeof source !== 'object') return []
    const { title, url, revision_url, updated_at, license_url } = source as Record<string, unknown>
    if (
      typeof title !== 'string' || typeof url !== 'string' || !ARTICLE_LINK.test(url)
      || typeof revision_url !== 'string' || !REVISION_LINK.test(revision_url)
      || typeof updated_at !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(updated_at)
      || license_url !== LICENSE
    ) return []
    const safeTitle = title.slice(0, 180).replace(/[^\p{L}\p{M}\p{N} ()'’.,:–—-]+/gu, ' ').trim()
    if (!safeTitle) return []
    return [`${index + 1}. [${safeTitle}](${url}) · [${text.revision} ${updated_at.slice(0, 10)}](${revision_url})`]
  })
  if (!links.length) return ''
  return `${SOURCE_SEPARATOR}**${text.heading}**\n\n${links.join('\n')}\n\n[CC BY-SA 4.0](${LICENSE})`
}
