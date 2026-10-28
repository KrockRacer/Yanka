import { useState, type FormEvent } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { AuthField, FormMessage, GoogleButton, PasswordField } from '../components/AuthControls'
import { useAuth } from '../contexts/AuthContext'
import { useSettings } from '../contexts/SettingsContext'
import { getAuthErrorMessage } from '../lib/authErrors'
import { getPageText } from '../i18n.pages'

export default function LoginPage() {
  const { signIn, signInWithGoogle, configured } = useAuth()
  const { settings } = useSettings()
  const location = useLocation()
  const text = getPageText(settings.language)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const from = (location.state as { from?: string } | null)?.from

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')

    if (!configured) {
      setError(text.authFirebaseMissing)
      return
    }

    setSubmitting(true)
    try {
      await signIn(email, password)
    } catch (reason) {
      setError(getAuthErrorMessage(reason, text))
    } finally {
      setSubmitting(false)
    }
  }

  async function google() {
    setError('')

    if (!configured) {
      setError(text.authFirebaseMissing)
      return
    }

    setSubmitting(true)
    try {
      await signInWithGoogle()
    } catch (reason) {
      setError(getAuthErrorMessage(reason, text))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="auth-form-page">
      <span className="auth-eyebrow">{text.navLogin}</span>
      <h1>{text.authLoginTitle}</h1>
      <p className="auth-subtitle">{text.authLoginSubtitle}</p>

      {from && <FormMessage kind="notice">{text.authRequired}</FormMessage>}
      {!configured && <FormMessage kind="notice">{text.authFirebaseMissing}</FormMessage>}
      {error && <FormMessage kind="error">{error}</FormMessage>}

      <form className="auth-form" onSubmit={submit}>
        <AuthField
          id="login-email"
          label={text.authEmail}
          type="email"
          value={email}
          onChange={setEmail}
          autoComplete="email"
          placeholder="you@example.com"
          disabled={submitting || !configured}
        />
        <PasswordField
          id="login-password"
          label={text.authPassword}
          value={password}
          onChange={setPassword}
          autoComplete="current-password"
          disabled={submitting || !configured}
          showLabel={text.authShowPassword}
          hideLabel={text.authHidePassword}
        />

        <div className="auth-inline-link">
          <Link to="/forgot-password">{text.authForgot}</Link>
        </div>

        <button
          className="button-primary auth-submit"
          type="submit"
          disabled={submitting || !configured}
        >
          {text.authLoginButton}
        </button>
      </form>

      <div className="auth-divider"><span>{text.authOr}</span></div>

      <GoogleButton
        label={text.authGoogle}
        onClick={() => void google()}
        disabled={submitting || !configured}
      />

      <p className="auth-switch">
        {text.authNoAccount} <Link to="/register">{text.navRegister}</Link>
      </p>
    </section>
  )
}
