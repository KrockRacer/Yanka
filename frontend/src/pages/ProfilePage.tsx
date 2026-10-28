import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import AppTopbar from '../components/AppTopbar'
import DeleteAccountDialog from '../components/DeleteAccountDialog'
import LanguageSwitch from '../components/LanguageSwitch'
import ProfileAvatar from '../components/ProfileAvatar'
import { PasswordField } from '../components/AuthControls'
import { useAuth } from '../contexts/AuthContext'
import { useChats } from '../contexts/ChatsContext'
import { useSettings } from '../contexts/SettingsContext'
import { getAuthErrorMessage } from '../lib/authErrors'
import { getUiText } from '../i18n'
import { getPageText } from '../i18n.pages'

const LOCALES = {
  be: 'be-BY',
  ru: 'ru-RU',
  en: 'en-US',
} as const

export default function ProfilePage() {
  const {
    user,
    displayName,
    emailVerified,
    updateDisplayName,
    changePassword,
    sendVerificationEmail,
    refreshUser,
    resetPassword,
    signOutUser,
  } = useAuth()
  const { conversations, loading: chatsLoading } = useChats()
  const { settings, updateSettings } = useSettings()
  const navigate = useNavigate()
  const text = getPageText(settings.language)
  const uiText = getUiText(settings.language)
  const [name, setName] = useState(displayName)
  const [nameSaving, setNameSaving] = useState(false)
  const [nameSaved, setNameSaved] = useState(false)
  const [nameError, setNameError] = useState('')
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

  const totals = useMemo(
    () => ({
      chats: conversations.length,
      messages: conversations.reduce((sum, conversation) => sum + conversation.messages.length, 0),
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

  if (!user) return null

  const accountEmail = user.email ?? ''
  const isPasswordUser = user.providerData.some((provider) => provider.providerId === 'password')
  const isGoogleUser = user.providerData.some((provider) => provider.providerId === 'google.com')
  const avatarUrl =
    user.photoURL ??
    user.providerData.find((provider) => provider.photoURL)?.photoURL ??
    null
  const providers = Array.from(
    new Set(user.providerData.map((provider) => provider.providerId)),
  )
  const providerLabels = providers.map((provider) => {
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
      <AppTopbar title={text.profileTitle} />

      <section className="account-page profile-page">
        <div className="settings-heading">
          <p className="eyebrow">{text.navProfile}</p>
          <h1>{text.profileTitle}</h1>
          <p>{text.profileSubtitle}</p>
        </div>

        <div className="profile-hero">
          <ProfileAvatar
            className="profile-avatar-large"
            name={displayName}
            email={user.email}
            photoURL={avatarUrl}
          />

          <div className="profile-identity">
            <div className="profile-name-row">
              <h2>{displayName || text.profileTitle}</h2>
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

        <div className="profile-grid">
          <section className="account-card profile-section">
            <div className="profile-section-head">
              <h2>{text.profileAccount}</h2>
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
                <Link className="button-secondary" to="/chat">{text.navChat}</Link>
              </div>
            </form>
          </section>

          <section className="account-card profile-section">
            <div className="profile-section-head">
              <h2>{text.profileQuickSettings}</h2>
              <p>{text.profileQuickSettingsDescription}</p>
            </div>

            <div className="profile-setting-row">
              <strong>{text.profileTheme}</strong>
              <div
                className="settings-theme-options profile-theme-options"
                role="group"
                aria-label={text.profileTheme}
              >
                <button
                  type="button"
                  className={settings.theme === 'system' ? 'selected' : ''}
                  aria-pressed={settings.theme === 'system'}
                  onClick={() => updateSettings({ theme: 'system' })}
                >
                  <span className="theme-preview theme-preview-system" aria-hidden="true" />
                  <span>{uiText.system}</span>
                </button>
                <button
                  type="button"
                  className={settings.theme === 'light' ? 'selected' : ''}
                  aria-pressed={settings.theme === 'light'}
                  onClick={() => updateSettings({ theme: 'light' })}
                >
                  <span className="theme-preview theme-preview-light" aria-hidden="true" />
                  <span>{uiText.light}</span>
                </button>
                <button
                  type="button"
                  className={settings.theme === 'dark' ? 'selected' : ''}
                  aria-pressed={settings.theme === 'dark'}
                  onClick={() => updateSettings({ theme: 'dark' })}
                >
                  <span className="theme-preview theme-preview-dark" aria-hidden="true" />
                  <span>{uiText.dark}</span>
                </button>
              </div>
            </div>

            <div className="profile-setting-row">
              <strong>{text.profileLanguage}</strong>
              <LanguageSwitch className="profile-language-switch" />
            </div>

            <Link className="profile-settings-link" to="/settings">
              {text.profileOpenSettings} →
            </Link>
          </section>
        </div>

        <section className="account-card profile-section">
          <div className="profile-section-head">
            <h2>{text.profileSecurity}</h2>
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

        <section className="account-card profile-section profile-danger">
          <div className="profile-section-head">
            <h2>{text.profileDangerZone}</h2>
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
