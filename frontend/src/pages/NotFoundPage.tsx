import { Link } from 'react-router-dom'
import { useSettings } from '../contexts/SettingsContext'
import { getPageText } from '../i18n.pages'

export default function NotFoundPage() {
  const { settings } = useSettings()
  const text = getPageText(settings.language)

  return (
    <section className="not-found-page">
      <span className="not-found-code">404</span>
      <h1>{text.notFoundTitle}</h1>
      <p>{text.notFoundText}</p>
      <div className="landing-actions">
        <Link className="button-primary" to="/">{text.notFoundCta}</Link>
        <Link className="button-secondary" to="/chat">{text.landingStart}</Link>
      </div>
    </section>
  )
}
