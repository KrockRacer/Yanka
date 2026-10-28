import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { AuthField, FormMessage, GoogleButton, PasswordField } from '../components/AuthControls'
import { useAuth } from '../contexts/AuthContext'
import { useSettings } from '../contexts/SettingsContext'
import { getAuthErrorMessage } from '../lib/authErrors'
import { getPageText } from '../i18n.pages'

export default function RegisterPage() {
  const { signUp, signInWithGoogle, configured } = useAuth()
  const { settings } = useSettings()
  const text = getPageText(settings.language)
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')

    if (!configured) {
      setError(text.authFirebaseMissing)
      return
    }

    if (password.length < 6) {
      setError(text.errors.weakPassword)
      return
    }

    if (password !== confirmPassword) {
      setError(text.authPasswordMismatch)
      return
    }

    setSubmitting(true)
    try {
      await signUp(email, password, name)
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
      <span className="auth-eyebrow">{text.navRegister}</span>
      <h1>{text.authRegisterTitle}</h1>
      <p className="auth-subtitle">{text.authRegisterSubtitle}</p>

      {!configured && <FormMessage kind="notice">{text.authFirebaseMissing}</FormMessage>}
      {error && <FormMessage kind="error">{error}</FormMessage>}

      <form className="auth-form" onSubmit={submit}>
        <AuthField
          id="register-name"
          label={text.authName}
          value={name}
          onChange={setName}
          autoComplete="name"
          required={false}
          disabled={submitting || !configured}
        />
        <AuthField
          id="register-email"
          label={text.authEmail}
          type="email"
          value={email}
          onChange={setEmail}
          autoComplete="email"
          placeholder="you@example.com"
          disabled={submitting || !configured}
        />
        <PasswordField
          id="register-password"
          label={text.authPassword}
          value={password}
          onChange={setPassword}
          autoComplete="new-password"
          minLength={6}
          disabled={submitting || !configured}
          showLabel={text.authShowPassword}
          hideLabel={text.authHidePassword}
        />
        <PasswordField
          id="register-password-confirm"
          label={text.authConfirmPassword}
          value={confirmPassword}
          onChange={setConfirmPassword}
          autoComplete="new-password"
          minLength={6}
          disabled={submitting || !configured}
          showLabel={text.authShowPassword}
          hideLabel={text.authHidePassword}
        />
        <p className="auth-hint">{text.authPasswordHint}</p>

        <button
          className="button-primary auth-submit"
          type="submit"
          disabled={submitting || !configured}
        >
          {text.authRegisterButton}
        </button>
      </form>

      <div className="auth-divider"><span>{text.authOr}</span></div>

      <GoogleButton
        label={text.authGoogle}
        onClick={() => void google()}
        disabled={submitting || !configured}
      />

      <p className="auth-switch">
        {text.authHaveAccount} <Link to="/login">{text.navLogin}</Link>
      </p>
    </section>
  )
}
