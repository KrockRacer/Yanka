import type { Language } from '../i18n'

export const SOURCE_SEPARATOR = '\n\n<!-- yanka-knowledge -->\n'

const labels = {
  be: {
    searching: 'Шукаю ў Беларускай Вікіпедыі…',
    searchingRules: 'Шукаю ў правілах беларускай мовы…',
    searchingEducation: 'Шукаю ў школьных матэрыялах…',
    heading: 'Матэрыялы, перададзеныя мадэлі',
    usedHeading: 'Крыніца вытрымкі',
    revision: 'Рэдакцыя',
    empty: 'Пошук не знайшоў прыдатных матэрыялаў.',
    unavailable: 'Беларуская Вікіпедыя цяпер недаступная для пошуку.',
    rulesEmpty: 'У базе не знойдзены адпаведны параграф.',
    rulesUnavailable: 'База правілаў беларускай мовы цяпер недаступная.',
    original: 'Даступная копія',
    educationEmpty: 'Навучальныя матэрыялы не знойдзены.',
    educationDisabled: 'Навучальны пошук выключаны.',
    educationUnavailable: 'Навучальная база недаступная.',
    modelKnowledge: 'Адказ на аснове ведаў Gemini. Крыніцы не перадаваліся.',
    subjects: ['Беларуская мова', 'Беларуская літаратура', 'Гісторыя Беларусі'],
    kinds: ['Падручнік', 'Літаратурны твор', 'Праграма', 'Вучэбны матэрыял'],
    grade: 'клас', page: 'старонка', exercise: 'практыкаванне', edition: 'выданне',
  },
  ru: {
    searching: 'Ищу в Белорусской Википедии…',
    searchingRules: 'Ищу в правилах белорусского языка…',
    searchingEducation: 'Ищу в школьных материалах…',
    heading: 'Материалы, переданные модели',
    usedHeading: 'Источник выдержки',
    revision: 'Редакция',
    empty: 'Поиск не нашёл подходящих материалов.',
    unavailable: 'Поиск в Белорусской Википедии сейчас недоступен.',
    rulesEmpty: 'В базе не найден подходящий параграф.',
    rulesUnavailable: 'База правил белорусского языка сейчас недоступна.',
    original: 'Доступная копия',
    educationEmpty: 'В школьной базе нет подходящих материалов.',
    educationDisabled: 'Поиск учебных материалов выключен.',
    educationUnavailable: 'Школьная база сейчас недоступна.',
    modelKnowledge: 'Ответ на основе знаний Gemini. Источники не передавались.',
    subjects: ['Белорусский язык', 'Белорусская литература', 'История Беларуси'],
    kinds: ['Учебник', 'Литературное произведение', 'Программа', 'Учебный материал'],
    grade: 'класс', page: 'страница', exercise: 'упражнение', edition: 'издание',
  },
  en: {
    searching: 'Searching Belarusian Wikipedia…',
    searchingRules: 'Searching the Belarusian language rules…',
    searchingEducation: 'Searching school materials…',
    heading: 'Materials supplied to the model',
    usedHeading: 'Excerpt source',
    revision: 'Revision',
    empty: 'The search found no relevant materials.',
    unavailable: 'Belarusian Wikipedia search is currently unavailable.',
    rulesEmpty: 'The rules database found no relevant paragraph.',
    rulesUnavailable: 'The Belarusian rules database is currently unavailable.',
    original: 'Accessible copy',
    educationEmpty: 'No suitable school materials were found.',
    educationDisabled: 'Search for school materials is disabled.',
    educationUnavailable: 'The school materials database is currently unavailable.',
    modelKnowledge: 'Answer based on Gemini’s knowledge. No sources were supplied.',
    subjects: ['Belarusian language', 'Belarusian literature', 'History of Belarus'],
    kinds: ['Textbook', 'Literary work', 'Curriculum', 'Educational resource'],
    grade: 'grade', page: 'page', exercise: 'exercise', edition: 'edition',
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
const SCHOOL_HOSTS = new Set([
  'adu.by', 'e-padruchnik.adu.by', 'e-vedy.adu.by', 'eior.by', 'padruchnik.com',
  'knihi.com', 'files.knihi.com', 'be.wikisource.org', 'github.com', 'akademy.by',
])
const SCHOOL_SUBJECTS = ['belarusian_language', 'belarusian_literature', 'belarusian_history']
const SCHOOL_KINDS = ['textbook', 'literary_work', 'curriculum', 'educational_resource']

function schoolUrl(value: unknown): string | null {
  if (typeof value !== 'string' || value.length > 1500 || /[\s\\<>()]/u.test(value)) return null
  try {
    const url = new URL(value)
    if (url.protocol === 'https:' && SCHOOL_HOSTS.has(url.host) && !url.username && !url.password) return url.href
  } catch {
    return null
  }
  return null
}

function markdownLabel(title: string): string {
  return title.slice(0, 180).replace(/[^\p{L}\p{M}\p{N} №()'’.,:–—-]+/gu, ' ').trim()
}

export function knowledgeAppendix(data: unknown, language: Language): string {
  if (!data || typeof data !== 'object') return ''
  const record = data as Record<string, unknown>
  const text = knowledgeLabels(language)
  const educationStatus = record.education_status
  const educationMessage = educationStatus === 'disabled' ? text.educationDisabled
    : educationStatus === 'no_results' ? text.educationEmpty
      : educationStatus === 'unavailable' ? text.educationUnavailable : ''
  const citations = sourceAppendix(record, text, !!educationMessage)
  const basis = record.answer_basis === 'model_knowledge' ? text.modelKnowledge : ''
  const parts = [educationMessage, citations, basis].filter(Boolean)
  return parts.length ? SOURCE_SEPARATOR + parts.join('\n\n') : ''
}

function sourceAppendix(
  record: Record<string, unknown>,
  text: ReturnType<typeof knowledgeLabels>,
  hasEducationMessage: boolean,
): string {
  const isLanguage = record.knowledge_source === 'language_rule'
  const isEducation = record.knowledge_source === 'education'
  if (record.knowledge_status === 'unavailable') {
    if (isEducation && hasEducationMessage) return ''
    return isEducation ? text.educationUnavailable : isLanguage ? text.rulesUnavailable : text.unavailable
  }
  if (record.knowledge_status === 'no_results') {
    if (isEducation && hasEducationMessage) return ''
    return isEducation ? text.educationEmpty : isLanguage ? text.rulesEmpty : text.empty
  }
  if (record.knowledge_status !== 'found' || !Array.isArray(record.sources)) return ''

  const links = record.sources.slice(0, 5).flatMap((source: unknown, index) => {
    if (!source || typeof source !== 'object') return []
    const fields = source as Record<string, unknown>
    const {
      title, url, revision_url, updated_at, license_url, kind, paragraph, rule_title, revision,
    } = fields
    const id = `\\[${index + 1}\\]`
    const schoolKind = typeof kind === 'string' ? SCHOOL_KINDS.indexOf(kind) : -1
    if (schoolKind >= 0) {
      const link = schoolUrl(url)
      const label = typeof title === 'string' ? markdownLabel(title) : ''
      const subject = typeof fields.subject === 'string' ? SCHOOL_SUBJECTS.indexOf(fields.subject) : -1
      if (!link || !label || subject < 0) return []
      const stamp = [text.kinds[schoolKind], text.subjects[subject]]
      const meta = (field: string) => typeof fields[field] === 'string' ? markdownLabel(fields[field]) : ''
      const addNumber = (field: string, prefix: string, suffix = '') => {
        const value = fields[field]
        if (typeof value === 'number' && Number.isInteger(value) && value > 0) stamp.push(`${prefix}${value}${suffix}`)
      }
      addNumber('grade', '', ` ${text.grade}`)
      const author = meta('author')
      if (author) stamp.push(author)
      addNumber('year', `${text.edition} `)
      const part = meta('part')
      const chapter = meta('chapter')
      if (part) stamp.push(part)
      if (chapter) stamp.push(chapter)
      addNumber('paragraph', '§ ')
      addNumber('printed_page', `${text.page} `)
      addNumber('pdf_page', 'PDF ')
      addNumber('exercise', `${text.exercise} `)
      return [`${id} [${label}](${link}) · ${stamp.join(' · ')}`]
    }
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
        `${id} § ${paragraph}. ${rule} · [${documentTitle}](${OFFICIAL_RULES}) · ` +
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
    return [`${id} [${safeTitle}](${url}) · [${text.revision} ${updated_at.slice(0, 10)}](${revision_url})`]
  })
  if (!links.length) return ''
  const wikiUsed = record.sources.some((source: unknown) =>
    source !== null && typeof source === 'object' && 'license_url' in source && source.license_url === LICENSE)
  const showLicense = record.provider === 'local' ? wikiUsed : !(isLanguage || isEducation)
  const license = showLicense ? `\n\n[CC BY-SA 4.0](${LICENSE})` : ''
  const heading = record.provider === 'local' ? text.usedHeading : text.heading
  return `**${heading}**\n\n${links.join('\n\n')}${license}`
}
