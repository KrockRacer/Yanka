import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import AppTopbar from '../components/AppTopbar'
import { useAuth } from '../contexts/AuthContext'
import { useSettings } from '../contexts/SettingsContext'
import { getUiText } from '../i18n'
import { getPageText } from '../i18n.pages'
import {
  DEFAULT_SETTINGS,
  getPresetAccentValue,
  PRESET_ACCENT_COLORS,
  type AppSettings,
  type PresetAccentColor,
} from '../lib/settings'

const THEMES = ['system', 'light', 'dark'] as const
const TEXT_SIZES = ['small', 'medium', 'large'] as const
const LANGUAGES = ['be', 'ru', 'en'] as const
const ACCENT_VALUES: Array<PresetAccentColor | 'custom'> = [...PRESET_ACCENT_COLORS, 'custom']
const LANGUAGE_LABELS: Record<(typeof LANGUAGES)[number], string> = {
  be: 'Беларуская',
  ru: 'Русский',
  en: 'English',
}

function handleRadioKeyDown<T extends string>(
  event: KeyboardEvent<HTMLButtonElement>,
  values: readonly T[],
  current: string,
  onChange: (value: T) => void,
) {
  const key = event.key
  if (!['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp', 'Home', 'End'].includes(key)) return

  const index = Math.max(0, values.indexOf(current as T))
  let next = index
  if (key === 'ArrowRight' || key === 'ArrowDown') next = (index + 1) % values.length
  if (key === 'ArrowLeft' || key === 'ArrowUp') next = (index - 1 + values.length) % values.length
  if (key === 'Home') next = 0
  if (key === 'End') next = values.length - 1
  if (next === index) return

  event.preventDefault()
  const group = event.currentTarget.closest('[role="radiogroup"]')
  const radios = Array.from(group?.querySelectorAll<HTMLButtonElement>('[role="radio"]') ?? [])
  radios[next]?.focus()
  onChange(values[next])
}

export default function SettingsPage() {
  const { settings, updateSettings, effectiveDark } = useSettings()
  const { user, displayName } = useAuth()
  const navigate = useNavigate()
  const [resetOpen, setResetOpen] = useState(false)
  const resetDialogRef = useRef<HTMLDialogElement>(null)
  const customInputRef = useRef<HTMLInputElement>(null)
  const t = getUiText(settings.language)
  const pageText = getPageText(settings.language)
  const accentValue = settings.accentColor === 'default' ? 'yellow' : settings.accentColor
  const themeLabels: Record<(typeof THEMES)[number], string> = {
    system: t.system,
    light: t.light,
    dark: t.dark,
  }
  const accentLabels: Record<PresetAccentColor, string> = {
    yellow: t.yellow,
    orange: t.orange,
    red: t.red,
    pink: t.pink,
    purple: t.purple,
    blue: t.blue,
    green: t.green,
    black: t.graphite,
  }
  const accentLabel = accentValue === 'custom' ? t.customColor : accentLabels[accentValue]

  const chooseTheme = (theme: AppSettings['theme']) => updateSettings({ theme })
  const chooseAccent = (color: PresetAccentColor | 'custom') => updateSettings({ accentColor: color })
  const chooseTextSize = (textSize: AppSettings['textSize']) => updateSettings({ textSize })
  const selectCustom = () => {
    updateSettings({ accentColor: 'custom' })
    customInputRef.current?.click()
  }

  useEffect(() => {
    const dialog = resetDialogRef.current
    if (!dialog) return
    if (resetOpen && !dialog.open) dialog.showModal()
    if (!resetOpen && dialog.open) dialog.close()
  }, [resetOpen])

  return (
    <>
      <AppTopbar title={t.settings} />

      <section className="settings-page pref-page" aria-labelledby="settings-title">
        <header className="pref-header">
          <p className="eyebrow">{t.personalize}</p>
          <h1 id="settings-title">{t.settings}</h1>
          <p>{t.appearance}</p>
        </header>

        {user && (
          <div className="pref-account">
            <div>
              <strong>{displayName || pageText.navProfile}</strong>
              <span>{user.email}</span>
            </div>
            <Link to="/profile">{pageText.navProfile}</Link>
          </div>
        )}

        <div className="pref-stack">
          <section className="pref-card" aria-labelledby="pref-appearance-title">
            <div className="pref-card-head">
              <div>
                <h2 id="pref-appearance-title">{t.appearanceSection}</h2>
                <p>{t.themeDescription}</p>
              </div>
            </div>

            <div className="pref-theme-grid" role="radiogroup" aria-label={t.mode}>
              {THEMES.map((theme) => {
                const selected = settings.theme === theme
                return (
                  <button
                    key={theme}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    tabIndex={selected ? 0 : -1}
                    className={`pref-theme-card ${selected ? 'is-selected' : ''}`}
                    onClick={() => chooseTheme(theme)}
                    onKeyDown={(event) => handleRadioKeyDown(event, THEMES, settings.theme, chooseTheme)}
                  >
                    <span className={`pref-theme-shot pref-theme-shot-${theme}`} aria-hidden="true" />
                    <span className="pref-theme-label">{themeLabels[theme]}</span>
                    {selected && (
                      <span className="pref-check" aria-hidden="true">
                        <svg viewBox="0 0 12 12"><path d="m2.2 6.1 2.3 2.3 5.3-5.2" /></svg>
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
          </section>

          <section className="pref-card" aria-labelledby="pref-accent-title">
            <div className="pref-card-head">
              <div>
                <h2 id="pref-accent-title">{t.accentSection}</h2>
                <p>{t.accentDescription}</p>
              </div>
              <span className="pref-current-accent">{accentLabel}</span>
            </div>

            <div className="pref-accent-layout">
              <div className="pref-accent-grid" role="radiogroup" aria-label={t.accent}>
                {PRESET_ACCENT_COLORS.map((color) => {
                  const selected = accentValue === color
                  return (
                    <button
                      key={color}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      aria-label={color === 'yellow' ? `${accentLabels[color]}, ${t.standard}` : accentLabels[color]}
                      title={accentLabels[color]}
                      tabIndex={selected ? 0 : -1}
                      className={`pref-accent ${selected ? 'is-selected' : ''}`}
                      onClick={() => chooseAccent(color)}
                      onKeyDown={(event) => handleRadioKeyDown(event, ACCENT_VALUES, accentValue, chooseAccent)}
                    >
                      <span className="pref-swatch" style={{ backgroundColor: getPresetAccentValue(color) }}>
                        {selected && (
                          <svg viewBox="0 0 12 12" aria-hidden="true"><path d="m2.2 6.1 2.3 2.3 5.3-5.2" /></svg>
                        )}
                      </span>
                      <span className="pref-accent-label">
                        {accentLabels[color]}
                        {color === 'yellow' && <small>{t.standard}</small>}
                      </span>
                    </button>
                  )
                })}

                <button
                  type="button"
                  role="radio"
                  aria-checked={accentValue === 'custom'}
                  aria-label={t.customColor}
                  title={t.customColor}
                  tabIndex={accentValue === 'custom' ? 0 : -1}
                  className={`pref-accent ${accentValue === 'custom' ? 'is-selected' : ''}`}
                  onClick={selectCustom}
                  onKeyDown={(event) => handleRadioKeyDown(event, ACCENT_VALUES, accentValue, chooseAccent)}
                >
                  <span className="pref-swatch" style={{ backgroundColor: settings.customColor }}>
                    {accentValue === 'custom' && (
                      <svg viewBox="0 0 12 12" aria-hidden="true"><path d="m2.2 6.1 2.3 2.3 5.3-5.2" /></svg>
                    )}
                  </span>
                  <span className="pref-accent-label">{t.customColor}</span>
                </button>
                <input
                  ref={customInputRef}
                  type="color"
                  className="pref-color-input"
                  tabIndex={-1}
                  aria-hidden="true"
                  value={settings.customColor}
                  onChange={(event) => updateSettings({ accentColor: 'custom', customColor: event.target.value })}
                />
              </div>

              <aside className="pref-preview" aria-label={t.preview}>
                <p className="pref-preview-title">{t.preview}</p>
                <div className="pref-preview-chat">
                  <div className="pref-preview-msg is-user">{t.previewUser}</div>
                  <div className="pref-preview-msg is-assistant">
                    <img src={effectiveDark ? '/Yanka_logo_white.png' : '/Yanka_logo.png'} alt="" />
                    <span>{t.previewAssistant}</span>
                  </div>
                </div>
              </aside>
            </div>
          </section>

          <section className="pref-card" aria-labelledby="pref-chat-title">
            <div className="pref-card-head">
              <div>
                <h2 id="pref-chat-title">{t.chatSection}</h2>
                <p>{t.textSizeDescription}</p>
              </div>
            </div>

            <div className="pref-row">
              <div className="pref-row-copy">
                <label className="pref-row-title" htmlFor="pref-language">{t.language}</label>
                <p id="pref-language-desc">{t.languageDescription}</p>
              </div>
              <div className="pref-select-wrap">
                <select
                  id="pref-language"
                  className="pref-select"
                  value={settings.language}
                  aria-describedby="pref-language-desc"
                  onChange={(event) => updateSettings({ language: event.target.value as AppSettings['language'] })}
                >
                  {LANGUAGES.map((language) => (
                    <option key={language} value={language}>{LANGUAGE_LABELS[language]}</option>
                  ))}
                </select>
                <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m5 7 5 5 5-5" /></svg>
              </div>
            </div>

            <div className="pref-row">
              <div className="pref-row-copy">
                <span className="pref-row-title" id="pref-text-size-title">{t.textSize}</span>
                <p id="pref-text-size-desc">{t.textSizeDescription}</p>
              </div>
              <div className="pref-segment" role="radiogroup" aria-labelledby="pref-text-size-title" aria-describedby="pref-text-size-desc">
                {TEXT_SIZES.map((size) => {
                  const selected = settings.textSize === size
                  const label = size === 'small' ? t.small : size === 'medium' ? t.medium : t.large
                  return (
                    <button
                      key={size}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      tabIndex={selected ? 0 : -1}
                      className={`pref-segment-option ${selected ? 'is-selected' : ''}`}
                      onClick={() => chooseTextSize(size)}
                      onKeyDown={(event) => handleRadioKeyDown(event, TEXT_SIZES, settings.textSize, chooseTextSize)}
                    >
                      <span className={`pref-aa pref-aa-${size}`} aria-hidden="true">Aa</span>
                      <span>{label}</span>
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="pref-row">
              <div className="pref-row-copy">
                <span className="pref-row-title" id="pref-animations-title">{t.animations}</span>
                <p id="pref-animations-desc">{t.animationsDescription}</p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={settings.animations}
                aria-labelledby="pref-animations-title"
                aria-describedby="pref-animations-desc"
                className={`pref-switch ${settings.animations ? 'is-on' : ''}`}
                onClick={() => updateSettings({ animations: !settings.animations })}
              >
                <span className="pref-switch-thumb" />
              </button>
            </div>
          </section>

          <section className="pref-card pref-card-data" aria-labelledby="pref-data-title">
            <div className="pref-card-head">
              <div>
                <h2 id="pref-data-title">{t.dataSection}</h2>
                <p>{t.resetDescription}</p>
              </div>
              <button type="button" className="pref-reset" onClick={() => setResetOpen(true)}>
                {t.resetSettings}
              </button>
            </div>
          </section>
        </div>

        <footer className="pref-footer">
          <p>{t.local}</p>
          <button type="button" className="pref-back" onClick={() => navigate('/chat')}>{t.back}</button>
        </footer>
      </section>

      <dialog
        ref={resetDialogRef}
        className="pref-dialog"
        aria-labelledby="pref-reset-title"
        aria-describedby="pref-reset-desc"
        onCancel={(event) => {
          event.preventDefault()
          setResetOpen(false)
        }}
        onClose={() => setResetOpen(false)}
      >
        <div className="pref-dialog-body">
          <h2 id="pref-reset-title">{t.resetConfirmTitle}</h2>
          <p id="pref-reset-desc">{t.resetConfirmText}</p>
          <div className="pref-dialog-actions">
            <button type="button" className="pref-dialog-cancel" onClick={() => setResetOpen(false)}>{t.cancel}</button>
            <button
              type="button"
              className="pref-dialog-confirm"
              onClick={() => {
                updateSettings({ ...DEFAULT_SETTINGS })
                setResetOpen(false)
              }}
            >
              {t.resetConfirm}
            </button>
          </div>
        </div>
      </dialog>
    </>
  )
}
