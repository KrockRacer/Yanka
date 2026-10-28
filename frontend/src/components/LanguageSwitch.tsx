import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { useSettings } from '../contexts/SettingsContext'
import { getUiText } from '../i18n'

const OPTIONS = [
  { value: 'be', label: 'Беларуская', code: 'BE' },
  { value: 'ru', label: 'Русский', code: 'RU' },
  { value: 'en', label: 'English', code: 'EN' },
] as const

type Props = {
  className?: string
}

export default function LanguageSwitch({ className = '' }: Props) {
  const { settings, updateSettings } = useSettings()
  const t = getUiText(settings.language)
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const listId = useId()
  const current = OPTIONS.find((option) => option.value === settings.language) ?? OPTIONS[0]

  // закрытие по клику вне списка
  useEffect(() => {
    if (!open) return

    function handlePointerDown(event: PointerEvent) {
      const target = event.target
      if (target instanceof Node && rootRef.current?.contains(target)) return
      setOpen(false)
    }

    document.addEventListener('pointerdown', handlePointerDown)
    return () => document.removeEventListener('pointerdown', handlePointerDown)
  }, [open])

  // при открытии фокус на выбранный язык
  useEffect(() => {
    if (!open) return
    const frame = window.requestAnimationFrame(() => {
      rootRef.current
        ?.querySelector<HTMLElement>('.language-switch-option.selected')
        ?.focus()
    })
    return () => window.cancelAnimationFrame(frame)
  }, [open])

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (!open) return

    if (event.key === 'Escape') {
      event.preventDefault()
      setOpen(false)
      triggerRef.current?.focus()
      return
    }

    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return

    event.preventDefault()
    const items = Array.from(
      rootRef.current?.querySelectorAll<HTMLElement>('.language-switch-option') ?? [],
    )
    if (!items.length) return

    const index = items.indexOf(document.activeElement as HTMLElement)
    const step = event.key === 'ArrowDown' ? 1 : -1
    items[(index + step + items.length) % items.length].focus()
  }

  return (
    <div
      ref={rootRef}
      className={`language-switch ${open ? 'open' : ''} ${className}`.trim()}
      onKeyDown={handleKeyDown}
    >
      <button
        ref={triggerRef}
        type="button"
        className="language-switch-trigger"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        aria-label={`${t.language}: ${current.label}`}
        onClick={() => setOpen((value) => !value)}
      >
        <svg className="language-switch-globe" viewBox="0 0 20 20" aria-hidden="true">
          <circle cx="10" cy="10" r="7.5" />
          <path d="M2.5 10h15M10 2.5c2.2 2.1 3.3 4.6 3.3 7.5s-1.1 5.4-3.3 7.5c-2.2-2.1-3.3-4.6-3.3-7.5S7.8 4.6 10 2.5Z" />
        </svg>
        <span>{current.label}</span>
        <svg className="language-switch-chevron" viewBox="0 0 20 20" aria-hidden="true">
          <path d="m5 7.5 5 5 5-5" />
        </svg>
      </button>

      {open && (
        <div id={listId} className="language-switch-list" role="listbox" aria-label={t.language}>
          {OPTIONS.map((option) => {
            const selected = option.value === settings.language
            return (
              <button
                key={option.value}
                type="button"
                role="option"
                aria-selected={selected}
                className={`language-switch-option ${selected ? 'selected' : ''}`}
                onClick={() => {
                  updateSettings({ language: option.value })
                  setOpen(false)
                  triggerRef.current?.focus()
                }}
              >
                <span className="language-switch-code">{option.code}</span>
                {option.label}
                {selected && <span className="language-switch-check" aria-hidden="true">✓</span>}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
