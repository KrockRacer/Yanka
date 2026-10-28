import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useAuth } from '../contexts/AuthContext'
import { useSettings } from '../contexts/SettingsContext'
import { getAuthErrorMessage } from '../lib/authErrors'
import { getPageText } from '../i18n.pages'

type Props = {
  passwordUser: boolean
  googleUser: boolean
  onClose: () => void
  onDeleted: () => void
}

export default function DeleteAccountDialog({
  passwordUser,
  googleUser,
  onClose,
  onDeleted,
}: Props) {
  const { user, deleteAccount } = useAuth()
  const { settings } = useSettings()
  const text = getPageText(settings.language)
  const passwordRef = useRef<HTMLInputElement>(null)
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (passwordUser) passwordRef.current?.focus()
  }, [passwordUser])

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape' && !submitting) onClose()
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose, submitting])

  async function confirm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')

    if (passwordUser && !password) {
      setError(text.errors.missingPassword)
      return
    }

    setSubmitting(true)
    try {
      await deleteAccount(passwordUser ? password : undefined)
      onDeleted()
    } catch (reason) {
      setError(getAuthErrorMessage(reason, text))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onMouseDown={() => {
        if (!submitting) onClose()
      }}
    >
      <div
        className="modal-card profile-delete-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="delete-account-title"
        aria-describedby="delete-account-description"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <h2 id="delete-account-title">{text.profileDeleteAccount}</h2>
        <p id="delete-account-description">{text.profileDeleteWarning}</p>

        {user?.email && <p className="profile-delete-email">{user.email}</p>}

        <form className="profile-delete-form" onSubmit={confirm}>
          {passwordUser ? (
            <label className="auth-field" htmlFor="delete-account-password">
              <span>{text.profileDeletePassword}</span>
              <input
                ref={passwordRef}
                id="delete-account-password"
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete="current-password"
                disabled={submitting}
              />
            </label>
          ) : googleUser ? (
            <p className="profile-delete-google">{text.profileDeleteGoogle}</p>
          ) : null}

          {error && <p className="form-error" role="alert">{error}</p>}

          <div className="modal-actions">
            <button
              type="button"
              className="button-secondary"
              onClick={onClose}
              disabled={submitting}
            >
              {text.profileCancel}
            </button>
            <button
              type="submit"
              className="profile-danger-button"
              disabled={submitting}
            >
              {submitting ? text.profileDeleting : text.profileDeleteConfirm}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
