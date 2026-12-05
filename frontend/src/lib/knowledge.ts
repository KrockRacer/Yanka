import type { Language } from '../i18n'

export const SOURCE_SEPARATOR = '\n\n<!-- yanka-knowledge -->\n'

const labels = {
  be: {
    searching: 'Шукаю ў Беларускай Вікіпедыі…',
    searchingRules: 'Шукаю ў правілах беларускай мовы…',
    heading: 'Матэрыялы, перададзеныя мадэлі',
    revision: 'Рэдакцыя',
    empty: 'Пошук не знайшоў прыдатных матэрыялаў.',
    unavailable: 'Беларуская Вікіпедыя цяпер недаступная для пошуку.',
    rulesEmpty: 'У базе не знойдзены адпаведны параграф.',
    rulesUnavailable: 'База правілаў беларускай мовы цяпер недаступная.',
    original: 'Даступная копія',
  },
  ru: {
    searching: 'Ищу в Белорусской Википедии…',
    searchingRules: 'Ищу в правилах белорусского языка…',
    heading: 'Материалы, переданные модели',
    revision: 'Редакция',
    empty: 'Поиск не нашёл подходящих материалов.',
    unavailable: 'Поиск в Белорусской Википедии сейчас недоступен.',
    rulesEmpty: 'В базе не найден подходящий параграф.',
    rulesUnavailable: 'База правил белорусского языка сейчас недоступна.',
    original: 'Доступная копия',
  },
  en: {
    searching: 'Searching Belarusian Wikipedia…',
    searchingRules: 'Searching the Belarusian language rules…',
    heading: 'Materials supplied to the model',
    revision: 'Revision',
    empty: 'The search found no relevant materials.',
    unavailable: 'Belarusian Wikipedia search is currently unavailable.',
    rulesEmpty: 'The rules database found no relevant paragraph.',
    rulesUnavailable: 'The Belarusian rules database is currently unavailable.',
    original: 'Accessible copy',
  },
}

export function knowledgeLabels(language: Language) {
  return labels[language]
}

const ARTICLE_LINK = /^https:\/\/be\.wikipedia\.org\/w\/index\.php\?curid=[1-9][0-9]*$/
const REVISION_LINK = /^https:\/\/be\.wikipedia\.org\/w\/index\.php\?oldid=[1-9][0-9]*$/
const LICENSE = 'https://creativecommons.org/licenses/by-sa/4.0/'
const OFFICIAL_RULES = 'https://etalonline.by/document/?regnum=h10800420'
const RULES_COPY = 'https://libelli.narod.ru/misc/rules.htm'

function markdownLabel(title: string): string {
  return title.slice(0, 180).replace(/[^\p{L}\p{M}\p{N} №()'’.,:–—-]+/gu, ' ').trim()
}

export function knowledgeAppendix(data: unknown, language: Language): string {
  if (!data || typeof data !== 'object') return ''
  const record = data as Record<string, unknown>
  const text = knowledgeLabels(language)
  const isLanguage = record.knowledge_source === 'language_rule'
  if (record.knowledge_status === 'unavailable') {
    return SOURCE_SEPARATOR + (isLanguage ? text.rulesUnavailable : text.unavailable)
  }
  if (record.knowledge_status === 'no_results') {
    return SOURCE_SEPARATOR + (isLanguage ? text.rulesEmpty : text.empty)
  }
  if (record.knowledge_status !== 'found' || !Array.isArray(record.sources)) return ''

  const links = record.sources.slice(0, 4).flatMap((source: unknown, index) => {
    if (!source || typeof source !== 'object') return []
    const {
      title, url, revision_url, updated_at, license_url, kind, paragraph, rule_title, revision,
    } = source as Record<string, unknown>
    if (kind === 'language_rule') {
      if (
        url !== OFFICIAL_RULES || revision_url !== RULES_COPY
        || typeof paragraph !== 'number' || !Number.isInteger(paragraph) || paragraph < 1 || paragraph > 66
        || typeof rule_title !== 'string' || typeof title !== 'string'
        || typeof revision !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(revision)
      ) return []
      const rule = markdownLabel(rule_title)
      const documentTitle = markdownLabel(title)
      if (!rule || !documentTitle) return []
      return [
        `${index + 1}. § ${paragraph}. ${rule} · [${documentTitle}](${OFFICIAL_RULES}) · ` +
        `${text.revision} ${revision} · [${text.original}](${RULES_COPY})`,
      ]
    }
    if (
      typeof title !== 'string' || typeof url !== 'string' || !ARTICLE_LINK.test(url)
      || typeof revision_url !== 'string' || !REVISION_LINK.test(revision_url)
      || typeof updated_at !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(updated_at)
      || license_url !== LICENSE
    ) return []
    const safeTitle = markdownLabel(title)
    if (!safeTitle) return []
    return [`${index + 1}. [${safeTitle}](${url}) · [${text.revision} ${updated_at.slice(0, 10)}](${revision_url})`]
  })
  if (!links.length) return ''
  const license = isLanguage ? '' : `\n\n[CC BY-SA 4.0](${LICENSE})`
  return `${SOURCE_SEPARATOR}**${text.heading}**\n\n${links.join('\n')}${license}`
}
