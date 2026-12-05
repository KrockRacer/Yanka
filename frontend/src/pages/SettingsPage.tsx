import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from 'react'
import { NavLink, Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Check,
  MessageSquare,
  Palette,
  ShieldCheck,
  UserRound,
  type LucideIcon,
} from 'lucide-react'
import DeleteAccountDialog from '../components/DeleteAccountDialog'
import FullPageLoader from '../components/FullPageLoader'
import ProfileAvatar from '../components/ProfileAvatar'
import Zorka from '../components/Zorka'
import { PasswordField } from '../components/AuthControls'
import { useAuth } from '../contexts/AuthContext'
import { useChats } from '../contexts/ChatsContext'
import { useSettings } from '../contexts/SettingsContext'
import { getAuthErrorMessage } from '../lib/authErrors'
import {
  DEFAULT_SETTINGS,
  getPresetAccentValue,
  PRESET_ACCENT_COLORS,
  RESPONSE_LANGUAGES,
  type AppSettings,
  type PresetAccentColor,
} from '../lib/settings'
import { getUiText } from '../i18n'
import { getPageText } from '../i18n.pages'

const THEMES = ['system', 'light', 'dark'] as const
const TEXT_SIZES = ['small', 'medium', 'large'] as const
const LANGUAGES = ['be', 'ru', 'en'] as const
const ACCENT_VALUES: Array<PresetAccentColor | 'custom'> = [...PRESET_ACCENT_COLORS, 'custom']
const LANGUAGE_LABELS: Record<(typeof LANGUAGES)[number], string> = {
  be: 'Беларуская',
  ru: 'Русский',
  en: 'English',
}
const LOCALES = {
  be: 'be-BY',
  ru: 'ru-RU',
  en: 'en-US',
} as const

type SettingsSection = {
  to: string
  label: string
  subtitle: string
  icon: LucideIcon
  authOnly?: boolean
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
  const { user } = useAuth()
  const { settings } = useSettings()
  const location = useLocation()
  const t = getUiText(settings.language)
  const pageText = getPageText(settings.language)
  const sections: SettingsSection[] = [
    {
      to: '/settings/profile',
      label: pageText.profileTitle,
      subtitle: pageText.profileSubtitle,
      icon: UserRound,
      authOnly: true,
    },
    {
      to: '/settings/appearance',
      label: t.appearanceSection,
      subtitle: t.themeDescription,
      icon: Palette,
    },
    {
      to: '/settings/chat',
      label: pageText.settingsChatTitle,
      subtitle: pageText.settingsChatSubtitle,
      icon: MessageSquare,
    },
    {
      to: '/settings/security',
      label: pageText.profileSecurity,
      subtitle: pageText.profileSecurityDescription,
      icon: ShieldCheck,
      authOnly: true,
    },
  ]
  const visibleSections = sections.filter(
    (section) => !section.authOnly || (user && !user.isAnonymous),
  )
  const activeSection = visibleSections.find((section) => location.pathname === section.to)
    ?? visibleSections[0]

  return (
    <section className="settings-page" aria-labelledby="settings-title">
      <div className="settings-layout">
        <header className="settings-heading">
          <h1 id="settings-title">{t.settings}</h1>
        </header>

        <header className="settings-section-head settings-current-section-head">
          <h2 id="settings-section-title">{activeSection.label}</h2>
          <p>{activeSection.subtitle}</p>
        </header>

        <nav className="settings-sections" aria-label={pageText.settingsSectionsLabel}>
          {visibleSections.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) => `settings-section-link${isActive ? ' is-active' : ''}`}
            >
              <span className="settings-section-icon" aria-hidden="true">
                <Icon size={18} strokeWidth={1.8} />
              </span>
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="settings-content">
          <Outlet />
        </div>
      </div>
    </section>
  )
}

export function SettingsRedirect() {
  const { user, loading } = useAuth()

  if (loading) return <FullPageLoader />

  return <Navigate
    to={user && !user.isAnonymous ? '/settings/profile' : '/settings/appearance'}
    replace
  />
}

export function SettingsProfile() {
  const {
    user,
    displayName,
    emailVerified,
    updateDisplayName,
    refreshUser,
  } = useAuth()
  const { conversations, loading: chatsLoading } = useChats()
  const { settings } = useSettings()
  const text = getPageText(settings.language)
  const [name, setName] = useState(displayName)
  const [nameSaving, setNameSaving] = useState(false)
  const [nameSaved, setNameSaved] = useState(false)
  const [nameError, setNameError] = useState('')

  const totals = useMemo(
    () => ({
      chats: conversations.length,
      messages: conversations.reduce((sum, conversation) => sum + conversation.messageCount, 0),
    }),
    [conversations],
  )

  useEffect(() => {
    if (!user || emailVerified) return undefined

    const handleFocus = () => {
      void refreshUser().catch(() => undefined)
    }

    window.addEventListener('focus', handleFocus)
    return () => window.removeEventListener('focus', handleFocus)
  }, [emailVerified, refreshUser, user])

  if (!user || user.isAnonymous) return null

  const avatarUrl =
    user.photoURL ??
    user.providerData.find((provider) => provider.photoURL)?.photoURL ??
    null
  const providerLabels = Array.from(
    new Set(user.providerData.map((provider) => provider.providerId)),
  ).map((provider) => {
    if (provider === 'google.com') return text.profileProviderGoogle
    if (provider === 'password') return text.profileProviderEmail
    return provider
  })

  function formatDate(value: string | null | undefined, withTime = false) {
    if (!value) return '—'

    const date = new Date(value)
    if (Number.isNaN(date.getTime())) return '—'

    return new Intl.DateTimeFormat(LOCALES[settings.language], {
      dateStyle: 'medium',
      ...(withTime ? { timeStyle: 'short' as const } : {}),
    } as Intl.DateTimeFormatOptions).format(date)
  }

  function formatNumber(value: number) {
    return new Intl.NumberFormat(LOCALES[settings.language]).format(value)
  }

  async function saveName(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setNameError('')
    setNameSaved(false)
    setNameSaving(true)

    try {
      await updateDisplayName(name)
      setName(name.trim())
      setNameSaved(true)
      window.setTimeout(() => setNameSaved(false), 1800)
    } catch (reason) {
      setNameError(getAuthErrorMessage(reason, text))
    } finally {
      setNameSaving(false)
    }
  }

  return (
    <section className="settings-section" aria-labelledby="settings-section-title">
      <div className="profile-hero">
        <ProfileAvatar
          className="profile-avatar-large"
          name={displayName}
          email={user.email}
          photoURL={avatarUrl}
        />

        <div className="profile-identity">
          <div className="profile-name-row">
            <h3>{displayName || text.profileTitle}</h3>
            <div className="profile-badges">
              {providerLabels.map((provider) => (
                <span className="profile-badge" key={provider}>{provider}</span>
              ))}
            </div>
          </div>

          <p className="profile-email">{user.email}</p>

          <div className="profile-meta">
            <span className={`profile-status ${emailVerified ? 'success' : 'warning'}`}>
              {emailVerified ? text.profileEmailVerified : text.profileEmailNotVerified}
            </span>
            <span>
              {text.profileMemberSince}: {formatDate(user.metadata.creationTime)}
            </span>
          </div>

          <p className="profile-avatar-hint">{text.profileAvatarHint}</p>
        </div>
      </div>

      <div className="profile-stats">
        <div className="profile-stat">
          <strong>{chatsLoading ? '—' : formatNumber(totals.chats)}</strong>
          <span>{text.profileStatsChats}</span>
        </div>
        <div className="profile-stat">
          <strong>{chatsLoading ? '—' : formatNumber(totals.messages)}</strong>
          <span>{text.profileStatsMessages}</span>
        </div>
        <div className="profile-stat">
          <strong>{formatDate(user.metadata.lastSignInTime, true)}</strong>
          <span>{text.profileLastLogin}</span>
        </div>
      </div>

      <section className="account-card profile-section" aria-labelledby="profile-account-title">
        <div className="profile-section-head">
          <h3 id="profile-account-title">{text.profileAccount}</h3>
          <p>{text.profileAccountDescription}</p>
        </div>

        <form className="account-form" onSubmit={saveName}>
          <label className="auth-field" htmlFor="profile-name">
            <span>{text.profileName}</span>
            <input
              id="profile-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              autoComplete="name"
              disabled={nameSaving}
            />
          </label>

          <label className="auth-field" htmlFor="profile-email">
            <span>{text.profileEmail}</span>
            <input id="profile-email" value={user.email ?? ''} readOnly />
          </label>

          {nameError && <p className="form-error" role="alert">{nameError}</p>}

          <div className="account-actions">
            <button className="button-primary" type="submit" disabled={nameSaving}>
              {nameSaving ? text.profileSaving : nameSaved ? text.profileSaved : text.profileSave}
            </button>
          </div>
        </form>
      </section>
    </section>
  )
}

export function SettingsAppearance() {
  const { settings, updateSettings } = useSettings()
  const t = getUiText(settings.language)
  const customInputRef = useRef<HTMLInputElement>(null)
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
  const selectCustom = () => {
    updateSettings({ accentColor: 'custom' })
    customInputRef.current?.click()
  }

  return (
    <section className="settings-section" aria-labelledby="settings-section-title">
      <div className="pref-stack">
        <section className="pref-card" aria-labelledby="pref-theme-title">
          <div className="pref-card-head">
            <div>
              <h3 id="pref-theme-title">{t.mode}</h3>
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
              <h3 id="pref-accent-title">{t.accentSection}</h3>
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
                  <Zorka size={20} />
                  <span>{t.previewAssistant}</span>
                </div>
              </div>
            </aside>
          </div>
        </section>
      </div>
    </section>
  )
}

function LanguageOptions<T extends AppSettings['language']>({
  id, label, description, options, value, onChange,
}: {
  id: string
  label: string
  description?: string
  options: readonly T[]
  value: T
  onChange: (language: T) => void
}) {
  return (
    <div className="pref-row">
      <div className="pref-row-copy">
        <span className="pref-row-title" id={id}>{label}</span>
        {description && <p id={`${id}-desc`}>{description}</p>}
      </div>
      <div
        className="pref-language-options"
        role="radiogroup"
        aria-labelledby={id}
        aria-describedby={description ? `${id}-desc` : undefined}
      >
        {options.map((language) => (
          <button
            key={language}
            className="pref-language-option"
            type="button"
            role="radio"
            aria-checked={value === language}
            tabIndex={value === language ? 0 : -1}
            onClick={() => onChange(language)}
            onKeyDown={(event) => handleRadioKeyDown(event, options, value, onChange)}
          >
            <span lang={language}>{LANGUAGE_LABELS[language]}</span>
            <Check size={14} aria-hidden="true" />
          </button>
        ))}
      </div>
    </div>
  )
}

export function SettingsChat() {
  const { settings, updateSettings } = useSettings()
  const t = getUiText(settings.language)
  const [resetOpen, setResetOpen] = useState(false)
  const resetDialogRef = useRef<HTMLDialogElement>(null)

  const chooseTextSize = (textSize: AppSettings['textSize']) => updateSettings({ textSize })

  useEffect(() => {
    const dialog = resetDialogRef.current
    if (!dialog) return
    if (resetOpen && !dialog.open) dialog.showModal()
    if (!resetOpen && dialog.open) dialog.close()
  }, [resetOpen])

  return (
    <>
      <section className="settings-section" aria-labelledby="settings-section-title">
        <div className="pref-stack">
          <section className="pref-card" aria-labelledby="pref-chat-title">
            <div className="pref-card-head">
              <h3 id="pref-chat-title">{t.chatSection}</h3>
            </div>

            <LanguageOptions
              id="pref-language"
              label={t.language}
              description={t.languageDescription}
              options={LANGUAGES}
              value={settings.language}
              onChange={(language) => updateSettings({ language })}
            />
            <LanguageOptions
              id="pref-response-language"
              label={t.responseLanguage}
              options={RESPONSE_LANGUAGES}
              value={settings.responseLanguage}
              onChange={(responseLanguage) => updateSettings({ responseLanguage })}
            />

            <div className="pref-row pref-text-size-row">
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
              <div className="pref-text-sample">
                <span className="pref-preview-title">{t.preview}</span>
                <div className="pref-preview-msg is-assistant">
                  <Zorka />
                  <span lang={settings.responseLanguage}>{getUiText(settings.responseLanguage).previewAssistant}</span>
                </div>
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
                <h3 id="pref-data-title">{t.dataSection}</h3>
                <p>{t.resetDescription}</p>
                <p className="pref-note">{t.local}</p>
              </div>
              <button
                type="button"
                className="pref-reset"
                aria-haspopup="dialog"
                onClick={() => setResetOpen(true)}
              >
                {t.resetSettings}
              </button>
            </div>
          </section>
        </div>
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

export function SettingsSecurity() {
  const {
    user,
    emailVerified,
    changePassword,
    sendVerificationEmail,
    refreshUser,
    resetPassword,
    signOutUser,
  } = useAuth()
  const { settings } = useSettings()
  const navigate = useNavigate()
  const text = getPageText(settings.language)
  const [verificationSending, setVerificationSending] = useState(false)
  const [verificationChecking, setVerificationChecking] = useState(false)
  const [verificationMessage, setVerificationMessage] = useState('')
  const [verificationError, setVerificationError] = useState('')
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [passwordSaving, setPasswordSaving] = useState(false)
  const [passwordMessage, setPasswordMessage] = useState('')
  const [passwordError, setPasswordError] = useState('')
  const [resetSending, setResetSending] = useState(false)
  const [resetMessage, setResetMessage] = useState('')
  const [resetError, setResetError] = useState('')
  const [deleteOpen, setDeleteOpen] = useState(false)

  useEffect(() => {
    if (!user || emailVerified) return undefined

    const handleFocus = () => {
      void refreshUser().catch(() => undefined)
    }

    window.addEventListener('focus', handleFocus)
    return () => window.removeEventListener('focus', handleFocus)
  }, [emailVerified, refreshUser, user])

  if (!user) return null

  const accountEmail = user.email ?? ''
  const isPasswordUser = user.providerData.some((provider) => provider.providerId === 'password')
  const isGoogleUser = user.providerData.some((provider) => provider.providerId === 'google.com')
  const providerLabels = Array.from(
    new Set(user.providerData.map((provider) => provider.providerId)),
  ).map((provider) => {
    if (provider === 'google.com') return text.profileProviderGoogle
    if (provider === 'password') return text.profileProviderEmail
    return provider
  })

  async function verifyEmail() {
    setVerificationMessage('')
    setVerificationError('')
    setVerificationSending(true)

    try {
      await sendVerificationEmail()
      setVerificationMessage(text.profileVerificationSent)
    } catch (reason) {
      setVerificationError(getAuthErrorMessage(reason, text))
    } finally {
      setVerificationSending(false)
    }
  }

  async function checkVerification() {
    setVerificationMessage('')
    setVerificationError('')
    setVerificationChecking(true)

    try {
      const verified = await refreshUser()
      setVerificationMessage(
        verified ? text.profileEmailVerified : text.profileEmailNotVerified,
      )
    } catch (reason) {
      setVerificationError(getAuthErrorMessage(reason, text))
    } finally {
      setVerificationChecking(false)
    }
  }

  async function savePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPasswordMessage('')
    setPasswordError('')

    if (!currentPassword) {
      setPasswordError(text.errors.missingPassword)
      return
    }

    if (newPassword.length < 6) {
      setPasswordError(text.errors.weakPassword)
      return
    }

    if (newPassword !== confirmPassword) {
      setPasswordError(text.authPasswordMismatch)
      return
    }

    setPasswordSaving(true)
    try {
      await changePassword(currentPassword, newPassword)
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      setPasswordMessage(text.profilePasswordChanged)
    } catch (reason) {
      setPasswordError(getAuthErrorMessage(reason, text))
    } finally {
      setPasswordSaving(false)
    }
  }

  async function sendReset() {
    setResetMessage('')
    setResetError('')

    if (!accountEmail) return

    setResetSending(true)
    try {
      await resetPassword(accountEmail)
      setResetMessage(text.authResetSent)
    } catch (reason) {
      setResetError(getAuthErrorMessage(reason, text))
    } finally {
      setResetSending(false)
    }
  }

  async function logout() {
    try {
      await signOutUser()
      navigate('/', { replace: true })
    } catch {
      window.alert(text.errors.generic)
    }
  }

  return (
    <>
      <section className="settings-section" aria-labelledby="settings-section-title">
        <section className="account-card profile-section" aria-labelledby="profile-security-card-title">
          <div className="profile-section-head">
            <h3 id="profile-security-card-title">{text.profileEmailStatus}</h3>
            <p>{text.profileSecurityDescription}</p>
          </div>

          <div className="profile-security-row">
            <div className="profile-security-copy">
              <strong>{text.profileEmailStatus}</strong>
              <span>
                {emailVerified ? text.profileEmailVerified : text.profileEmailNotVerified}
              </span>
            </div>
            <div className="profile-security-actions">
              {!emailVerified && (
                <button
                  className="button-secondary"
                  type="button"
                  onClick={() => void verifyEmail()}
                  disabled={verificationSending}
                >
                  {verificationSending ? text.profileSending : text.profileVerifyEmail}
                </button>
              )}
              <button
                className="button-secondary"
                type="button"
                onClick={() => void checkVerification()}
                disabled={verificationChecking}
              >
                {verificationChecking ? text.profileChecking : text.profileCheckVerification}
              </button>
            </div>
          </div>

          {verificationMessage && (
            <p className="form-message success" role="status">{verificationMessage}</p>
          )}
          {verificationError && (
            <p className="form-error" role="alert">{verificationError}</p>
          )}

          <div className="settings-divider" />

          {isPasswordUser ? (
            <form className="profile-password-form" onSubmit={savePassword}>
              <div className="profile-section-subhead">
                <h3>{text.profileChangePassword}</h3>
                <p>{text.profileChangePasswordDescription}</p>
              </div>

              <div className="profile-password-fields">
                <PasswordField
                  id="profile-current-password"
                  label={text.profileCurrentPassword}
                  value={currentPassword}
                  onChange={setCurrentPassword}
                  autoComplete="current-password"
                  disabled={passwordSaving}
                  showLabel={text.authShowPassword}
                  hideLabel={text.authHidePassword}
                />
                <PasswordField
                  id="profile-new-password"
                  label={text.profileNewPassword}
                  value={newPassword}
                  onChange={setNewPassword}
                  autoComplete="new-password"
                  minLength={6}
                  disabled={passwordSaving}
                  showLabel={text.authShowPassword}
                  hideLabel={text.authHidePassword}
                />
                <PasswordField
                  id="profile-confirm-password"
                  label={text.authConfirmPassword}
                  value={confirmPassword}
                  onChange={setConfirmPassword}
                  autoComplete="new-password"
                  minLength={6}
                  disabled={passwordSaving}
                  showLabel={text.authShowPassword}
                  hideLabel={text.authHidePassword}
                />
              </div>

              {passwordError && <p className="form-error" role="alert">{passwordError}</p>}
              {passwordMessage && (
                <p className="form-message success" role="status">{passwordMessage}</p>
              )}

              <div className="profile-security-actions">
                <button className="button-primary" type="submit" disabled={passwordSaving}>
                  {passwordSaving ? text.profileSaving : text.profileChangePasswordButton}
                </button>
                <button
                  className="button-secondary"
                  type="button"
                  onClick={() => void sendReset()}
                  disabled={resetSending}
                >
                  {resetSending ? text.profileSending : text.profileResetPassword}
                </button>
              </div>

              {resetMessage && (
                <p className="form-message success" role="status">{resetMessage}</p>
              )}
              {resetError && <p className="form-error" role="alert">{resetError}</p>}
            </form>
          ) : (
            <div className="profile-password-note">
              <strong>{text.profileChangePassword}</strong>
              <p>{text.profilePasswordGoogle}</p>
            </div>
          )}

          <div className="settings-divider" />

          <div className="profile-security-row">
            <div className="profile-security-copy">
              <strong>{text.profileProvider}</strong>
              <span>{providerLabels.join(' · ')}</span>
            </div>
            <button className="button-secondary" type="button" onClick={() => void logout()}>
              {text.profileLogout}
            </button>
          </div>
        </section>

        <section className="account-card profile-section profile-danger" aria-labelledby="profile-danger-title">
          <div className="profile-section-head">
            <h3 id="profile-danger-title">{text.profileDangerZone}</h3>
            <p>{text.profileDeleteDescription}</p>
          </div>
          <button
            className="profile-danger-button"
            type="button"
            onClick={() => setDeleteOpen(true)}
          >
            {text.profileDeleteAccount}
          </button>
        </section>
      </section>

      {deleteOpen && (
        <DeleteAccountDialog
          passwordUser={isPasswordUser}
          googleUser={isGoogleUser}
          onClose={() => setDeleteOpen(false)}
          onDeleted={() => navigate('/', { replace: true })}
        />
      )}
    </>
  )
}
