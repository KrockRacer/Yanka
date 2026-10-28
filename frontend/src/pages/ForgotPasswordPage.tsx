import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { AuthField, FormMessage } from '../components/AuthControls'
import { useAuth } from '../contexts/AuthContext'
import { useSettings } from '../contexts/SettingsContext'
import { getAuthErrorMessage } from '../lib/authErrors'
import { getPageText } from '../i18n.pages'

export default function ForgotPasswordPage() {
  const { resetPassword, configured } = useAuth()
  const { settings } = useSettings()
  const text = getPageText(settings.language)
  const [email, setEmail] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')

    if (!configured) {
      setError(text.authFirebaseMissing)
      return
    }

    setSubmitting(true)
    try {
      await resetPassword(email)
      setSent(true)
    } catch (reason) {
      setError(getAuthErrorMessage(reason, text))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="auth-form-page">
      <span className="auth-eyebrow">{text.authResetTitle}</span>
      <h1>{text.authResetTitle}</h1>
      <p className="auth-subtitle">{text.authResetSubtitle}</p>

      {!configured && <FormMessage kind="notice">{text.authFirebaseMissing}</FormMessage>}
      {error && <FormMessage kind="error">{error}</FormMessage>}
      {sent && <FormMessage kind="success">{text.authResetSent}</FormMessage>}

      {!sent && (
        <form className="auth-form" onSubmit={submit}>
          <AuthField
            id="reset-email"
            label={text.authEmail}
            type="email"
            value={email}
            onChange={setEmail}
            autoComplete="email"
            placeholder="you@example.com"
            disabled={submitting || !configured}
          />

          <button
            className="button-primary auth-submit"
            type="submit"
            disabled={submitting || !configured}
          >
            {text.authResetButton}
          </button>
        </form>
      )}

      <p className="auth-switch">
        <Link to="/login">← {text.authBackToLogin}</Link>
      </p>
    </section>
  )
}
