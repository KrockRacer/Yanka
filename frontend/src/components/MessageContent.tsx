import {
  Children,
  isValidElement,
  memo,
  useEffect,
  useRef,
  useState,
  type ComponentProps,
  type ReactNode,
} from 'react'
import ReactMarkdown, {
  type Components,
  type ExtraProps,
  type UrlTransform,
} from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { useSettings } from '../contexts/SettingsContext'
import { getUiText } from '../i18n'
import { SOURCE_SEPARATOR } from '../lib/knowledge'

const REMARK_PLUGINS = [remarkGfm]
const DISALLOWED_ELEMENTS = ['img']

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

function getSafeHref(value: string) {
  const href = value.trim()
  return /^(https?:\/\/|mailto:)/i.test(href) ? href : null
}

const urlTransform: UrlTransform = (url) => getSafeHref(url)

function MarkdownLink({
  href,
  children,
  className,
  title,
}: ComponentProps<'a'> & ExtraProps) {
  const safeHref = href ? getSafeHref(href) : null

  if (!safeHref) {
    return <span className={className}>{children}</span>
  }

  return (
    <a
      href={safeHref}
      className={className}
      title={title}
      target="_blank"
      rel="noopener noreferrer"
    >
      {children}
    </a>
  )
}

function textFromChildren(children: ReactNode) {
  return Children.toArray(children)
    .map((child) =>
      typeof child === 'string' || typeof child === 'number' ? String(child) : '',
    )
    .join('')
}

function CodeBlock({ lang, text }: { lang: string; text: string }) {
  const { settings } = useSettings()
  const [copied, setCopied] = useState(false)
  const timerRef = useRef<number | undefined>(undefined)
  const t = getUiText(settings.language)
  const copyLabel = copied ? t.copied : t.copyCode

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
        <button
          type="button"
          onClick={() => void handleCopy()}
          aria-label={copyLabel}
        >
          {copyLabel}
        </button>
        <span className="sr-only" role="status" aria-live="polite">
          {copied ? t.copied : ''}
        </span>
      </div>
      <pre>
        <code>{text}</code>
      </pre>
    </div>
  )
}

type CodeChildProps = {
  className?: string
  children?: ReactNode
}

function MarkdownPre({ children }: ComponentProps<'pre'> & ExtraProps) {
  const child = Children.toArray(children)[0]

  if (!isValidElement<CodeChildProps>(child)) {
    return <pre>{children}</pre>
  }

  const language = /(?:^|\s)language-([^\s]+)/.exec(child.props.className ?? '')?.[1] ?? ''
  const code = textFromChildren(child.props.children).replace(/\n$/, '')

  return <CodeBlock lang={language} text={code} />
}

const MARKDOWN_COMPONENTS: Components = {
  a: MarkdownLink,
  pre: MarkdownPre,
}

function MarkdownBody({ content }: { content: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={REMARK_PLUGINS}
      components={MARKDOWN_COMPONENTS}
      disallowedElements={DISALLOWED_ELEMENTS}
      skipHtml
      urlTransform={urlTransform}
    >
      {content}
    </ReactMarkdown>
  )
}

function MessageContent({ content }: { content: string }) {
  const [answer, appendix] = content.split(SOURCE_SEPARATOR, 2)
  return (
    <>
      <MarkdownBody content={answer} />
      {appendix && <aside className="knowledge-appendix"><MarkdownBody content={appendix} /></aside>}
    </>
  )
}

export default memo(MessageContent)
