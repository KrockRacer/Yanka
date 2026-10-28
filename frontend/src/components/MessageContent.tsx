import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useSettings } from '../contexts/SettingsContext'

type ListItem = { text: string; children: Block[] }

type Block =
  | { type: 'paragraph'; text: string }
  | { type: 'heading'; level: number; text: string }
  | { type: 'code'; lang: string; text: string }
  | { type: 'quote'; blocks: Block[] }
  | { type: 'list'; ordered: boolean; start: number; items: ListItem[] }
  | { type: 'table'; header: string[]; rows: string[][] }
  | { type: 'hr' }

const FENCE_RE = /^\s*(`{3,}|~{3,})\s*([^\s`]*)/
const HEADING_RE = /^\s{0,3}(#{1,6})\s+(.+?)\s*$/
const HR_RE = /^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/
const QUOTE_RE = /^\s{0,3}>/
const LIST_RE = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/
const TABLE_SEP_RE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/

function lineIndent(line: string) {
  const match = line.match(/^\s*/)
  return (match ? match[0] : '').replace(/\t/g, '    ').length
}

function isBlockStart(line: string, next: string | undefined, interruptingParagraph = false) {
  if (FENCE_RE.test(line) || HEADING_RE.test(line) || HR_RE.test(line) || QUOTE_RE.test(line)) {
    return true
  }

  const list = line.match(LIST_RE)
  if (list) {
    // нумерованный список может прервать абзац только если начинается с 1
    return !interruptingParagraph || !/\d/.test(list[2]) || /^1[.)]$/.test(list[2])
  }

  return Boolean(next && line.includes('|') && TABLE_SEP_RE.test(next))
}

function splitRow(line: string) {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim())
}

function dedent(lines: string[]) {
  const indents = lines.filter((line) => line.trim()).map(lineIndent)
  const min = indents.length ? Math.min(...indents) : 0
  return lines.map((line) => (line.trim() ? line.replace(/\t/g, '    ').slice(min) : ''))
}

function parseList(lines: string[], start: number): { block: Block; next: number } {
  const first = lines[start].match(LIST_RE)!
  const baseIndent = lineIndent(lines[start])
  const ordered = /\d/.test(first[2])
  const startNumber = ordered ? parseInt(first[2], 10) : 1
  const items: ListItem[] = []
  let current: { textLines: string[]; childLines: string[] } | null = null
  let i = start

  const finishItem = (item: { textLines: string[]; childLines: string[] }): ListItem => ({
    text: item.textLines.join('\n'),
    children: item.childLines.length ? parseLines(dedent(item.childLines)) : [],
  })

  while (i < lines.length) {
    const line = lines[i]

    if (!line.trim()) {
      let j = i + 1
      while (j < lines.length && !lines[j].trim()) j++
      if (j >= lines.length) {
        i = j
        break
      }

      const nextMatch = lines[j].match(LIST_RE)
      const nextIndent = lineIndent(lines[j])
      const sameType = nextMatch ? /\d/.test(nextMatch[2]) === ordered : false
      const belongs = nextIndent > baseIndent || (Boolean(nextMatch) && nextIndent >= baseIndent && sameType)
      if (!belongs) break

      if (current && current.childLines.length) current.childLines.push('')
      i++
      continue
    }

    const indent = lineIndent(line)
    const match = line.match(LIST_RE)

    if (match && indent < baseIndent + 2) {
      if (indent < baseIndent) break
      if (/\d/.test(match[2]) !== ordered) break

      if (current) items.push(finishItem(current))
      current = { textLines: [match[3]], childLines: [] }
      i++
      continue
    }

    if (!current) break

    if (indent > baseIndent) {
      if (match || current.childLines.length) current.childLines.push(line)
      else current.textLines.push(line.trim())
      i++
      continue
    }

    if (!isBlockStart(line, lines[i + 1])) {
      current.textLines.push(line.trim())
      i++
      continue
    }

    break
  }

  if (current) items.push(finishItem(current))
  return { block: { type: 'list', ordered, start: startNumber, items }, next: i }
}

function parseLines(lines: string[]): Block[] {
  const blocks: Block[] = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]

    if (!line.trim()) {
      i++
      continue
    }

    const fence = line.match(FENCE_RE)
    if (fence) {
      const marker = fence[1]
      const closing = new RegExp(`^\\s*${marker[0]}{${marker.length},}\\s*$`)
      const body: string[] = []
      i++
      while (i < lines.length && !closing.test(lines[i])) {
        body.push(lines[i])
        i++
      }
      i++ // закрывающая ограда (во время стриминга её ещё может не быть)
      blocks.push({ type: 'code', lang: fence[2], text: body.join('\n') })
      continue
    }

    const heading = line.match(HEADING_RE)
    if (heading) {
      blocks.push({ type: 'heading', level: heading[1].length, text: heading[2] })
      i++
      continue
    }

    if (HR_RE.test(line)) {
      blocks.push({ type: 'hr' })
      i++
      continue
    }

    if (QUOTE_RE.test(line)) {
      const quoted: string[] = []
      while (i < lines.length && QUOTE_RE.test(lines[i])) {
        quoted.push(lines[i].replace(/^\s{0,3}>\s?/, ''))
        i++
      }
      blocks.push({ type: 'quote', blocks: parseLines(quoted) })
      continue
    }

    if (line.includes('|') && lines[i + 1] !== undefined && TABLE_SEP_RE.test(lines[i + 1])) {
      const header = splitRow(line)
      const rows: string[][] = []
      i += 2
      while (i < lines.length && lines[i].trim() && lines[i].includes('|')) {
        rows.push(splitRow(lines[i]))
        i++
      }
      blocks.push({ type: 'table', header, rows })
      continue
    }

    if (LIST_RE.test(line)) {
      const { block, next } = parseList(lines, i)
      blocks.push(block)
      i = next
      continue
    }

    const paragraph = [line]
    i++
    while (i < lines.length && lines[i].trim() && !isBlockStart(lines[i], lines[i + 1], true)) {
      paragraph.push(lines[i])
      i++
    }
    blocks.push({ type: 'paragraph', text: paragraph.map((part) => part.trim()).join('\n') })
  }

  return blocks
}

function parseBlocks(source: string): Block[] {
  return parseLines(source.replace(/\r\n?/g, '\n').split('\n'))
}

/* ------------------------------- inline -------------------------------- */

type InlineRule = {
  re: RegExp
  render: (match: RegExpExecArray, key: string) => ReactNode
}

const INLINE_RULES: InlineRule[] = [
  { re: /\\([\\`*_{}[\]()#+\-.!~|>])/, render: (match) => match[1] },
  { re: /`([^`\n]+)`/, render: (match, key) => <code key={key}>{match[1]}</code> },
  {
    re: /\[([^\]\n]+)\]\(((?:https?:\/\/|mailto:)[^\s)]+)\)/,
    render: (match, key) => (
      <a key={key} href={match[2]} target="_blank" rel="noopener noreferrer">
        {renderInline(match[1], key)}
      </a>
    ),
  },
  {
    re: /\*\*(\S(?:[^\n]*?\S)?)\*\*/,
    render: (match, key) => <strong key={key}>{renderInline(match[1], key)}</strong>,
  },
  {
    re: /~~(\S(?:[^\n]*?\S)?)~~/,
    render: (match, key) => <del key={key}>{renderInline(match[1], key)}</del>,
  },
  {
    re: /\*(\S(?:[^*\n]*?\S)?)\*/,
    render: (match, key) => <em key={key}>{renderInline(match[1], key)}</em>,
  },
  {
    re: /https?:\/\/[^\s<>]+[^\s<>.,;:!?'")\]]/,
    render: (match, key) => (
      <a key={key} href={match[0]} target="_blank" rel="noopener noreferrer">
        {match[0]}
      </a>
    ),
  },
]

function renderInline(text: string, keyPrefix: string): ReactNode[] {
  const nodes: ReactNode[] = []
  let rest = text
  let counter = 0

  while (rest) {
    let best: { index: number; match: RegExpExecArray; rule: InlineRule } | null = null

    for (const rule of INLINE_RULES) {
      const match = rule.re.exec(rest)
      if (match && (!best || match.index < best.index)) {
        best = { index: match.index, match, rule }
      }
    }

    if (!best) {
      nodes.push(rest)
      break
    }

    if (best.index > 0) nodes.push(rest.slice(0, best.index))
    nodes.push(best.rule.render(best.match, `${keyPrefix}-${counter++}`))
    rest = rest.slice(best.index + best.match[0].length)
  }

  return nodes
}

/* ------------------------------ code block ------------------------------ */

const COPY_LABELS = {
  be: ['Скапіяваць', 'Скапіявана'],
  ru: ['Копировать', 'Скопировано'],
  en: ['Copy', 'Copied'],
} as const

async function copyText(text: string) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return
    }
  } catch {
    // пробуем запасной способ ниже
  }

  // на http (например, по адресу в локальной сети) clipboard API недоступен
  const area = document.createElement('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.opacity = '0'
  document.body.appendChild(area)
  area.select()
  try {
    document.execCommand('copy')
  } finally {
    document.body.removeChild(area)
  }
}

function CodeBlock({ lang, text }: { lang: string; text: string }) {
  const { settings } = useSettings()
  const [copied, setCopied] = useState(false)
  const timerRef = useRef<number | undefined>(undefined)
  const labels = COPY_LABELS[settings.language as keyof typeof COPY_LABELS] ?? COPY_LABELS.be

  useEffect(() => () => window.clearTimeout(timerRef.current), [])

  async function handleCopy() {
    await copyText(text)
    setCopied(true)
    window.clearTimeout(timerRef.current)
    timerRef.current = window.setTimeout(() => setCopied(false), 1600)
  }

  return (
    <div className="code-block">
      <div className="code-header">
        <span>{lang || 'code'}</span>
        <button type="button" onClick={() => void handleCopy()}>
          {copied ? labels[1] : labels[0]}
        </button>
      </div>
      <pre>
        <code>{text}</code>
      </pre>
    </div>
  )
}

/* -------------------------------- render -------------------------------- */

function renderBlocks(blocks: Block[], keyPrefix: string): ReactNode[] {
  return blocks.map((block, index) => {
    const key = `${keyPrefix}${index}`

    switch (block.type) {
      case 'code':
        return <CodeBlock key={key} lang={block.lang} text={block.text} />

      case 'heading': {
        const Tag = `h${block.level}` as 'h1' | 'h2' | 'h3' | 'h4' | 'h5' | 'h6'
        return <Tag key={key}>{renderInline(block.text, key)}</Tag>
      }

      case 'hr':
        return <hr key={key} />

      case 'quote':
        return <blockquote key={key}>{renderBlocks(block.blocks, `${key}q`)}</blockquote>

      case 'list': {
        const items = block.items.map((item, itemIndex) => {
          const itemKey = `${key}-${itemIndex}`
          return (
            <li key={itemKey}>
              {renderInline(item.text, itemKey)}
              {item.children.length > 0 && renderBlocks(item.children, `${itemKey}c`)}
            </li>
          )
        })

        return block.ordered ? (
          <ol key={key} start={block.start !== 1 ? block.start : undefined}>{items}</ol>
        ) : (
          <ul key={key}>{items}</ul>
        )
      }

      case 'table':
        return (
          <table key={key}>
            <thead>
              <tr>
                {block.header.map((cell, cellIndex) => (
                  <th key={cellIndex}>{renderInline(cell, `${key}h${cellIndex}`)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {row.map((cell, cellIndex) => (
                    <td key={cellIndex}>{renderInline(cell, `${key}r${rowIndex}c${cellIndex}`)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        )

      default:
        return <p key={key}>{renderInline(block.text, key)}</p>
    }
  })
}

export default function MessageContent({ content }: { content: string }) {
  const blocks = useMemo(() => parseBlocks(content), [content])
  return <Fragment>{renderBlocks(blocks, 'b')}</Fragment>
}
