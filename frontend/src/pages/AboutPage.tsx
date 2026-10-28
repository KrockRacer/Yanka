import { Link } from 'react-router-dom'
import { useSettings } from '../contexts/SettingsContext'
import { getPageText } from '../i18n.pages'

export default function AboutPage() {
  const { settings } = useSettings()
  const text = getPageText(settings.language)

  return (
    <section className="about-page">
      <div className="about-intro">
        <span className="public-eyebrow">{text.aboutEyebrow}</span>
        <h1>{text.aboutTitle}</h1>
        <p className="about-lead">{text.aboutLead}</p>
      </div>

      <div className="about-grid">
        <article className="about-card">
          <span aria-hidden="true">01</span>
          <h2>{text.landingFeature1Title}</h2>
          <p>{text.aboutP1}</p>
        </article>
        <article className="about-card">
          <span aria-hidden="true">02</span>
          <h2>{text.landingFeature3Title}</h2>
          <p>{text.aboutP2}</p>
        </article>
        <article className="about-card">
          <span aria-hidden="true">03</span>
          <h2>{text.landingFeature2Title}</h2>
          <p>{text.aboutP3}</p>
        </article>
      </div>

      <div className="about-actions">
        <Link className="button-primary" to="/chat">{text.landingStart}</Link>
        <Link className="button-secondary" to="/">{text.aboutBack}</Link>
      </div>
    </section>
  )
}
