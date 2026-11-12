import { Link } from 'react-router-dom'
import { Zap, Shield, MessageSquare } from 'lucide-react'
import Zorka from '../components/Zorka'
import BynSign from '../components/BynSign'
import { useAuth } from '../contexts/AuthContext'
import { useSettings } from '../contexts/SettingsContext'
import { getPageText } from '../i18n.pages'

export default function LandingPage() {
  const { user } = useAuth()
  const { settings } = useSettings()
  const text = getPageText(settings.language)

  return (
    <>
      <section className="landing-hero">
        <div className="landing-copy">
          <span className="public-eyebrow">{text.landingEyebrow}</span>
          <h1>{text.landingTitle}</h1>
          <p>{text.landingSubtitle}</p>

          <div className="landing-actions">
            <Link className="button-primary" to="/chat">{text.landingStart}</Link>
            <Link className="button-secondary" to="/about">{text.landingAbout}</Link>
          </div>

          {(!user || user.isAnonymous) && (
            <p className="landing-note">
              {text.authRegisterSubtitle}{' '}
              <Link to="/register">{text.navRegister}</Link>
            </p>
          )}

          <div className="landing-stats">
            <div><strong>∞</strong><span>{text.landingStatsChats}</span></div>
            <div><strong>3</strong><span>{text.landingStatsLanguages}</span></div>
            <div>
              <strong>
                0 <BynSign />
                <span className="sr-only">{text.landingStatsFreeCurrency}</span>
              </strong>
              <span>{text.landingStatsFree}</span>
            </div>
          </div>
        </div>

        <div className="landing-visual" aria-hidden="true">
          <div className="landing-preview">
            <div className="landing-preview-bar">
              <Zorka size={30} />
              <strong>{text.landingPreviewTitle}</strong>
              <span className="landing-preview-dot" />
            </div>
            <div className="landing-preview-body">
              <div className="preview-bubble user">{text.landingPreviewQuestion}</div>
              <div className="preview-bubble assistant">
                <Zorka size={24} />
                <p>{text.landingPreviewAnswer}</p>
              </div>
            </div>
            <div className="landing-preview-input">
              <span>{text.landingPreviewQuestion}</span>
              <i>↑</i>
            </div>
          </div>
          <span className="landing-glow" />
        </div>
      </section>

      <section className="landing-features">
        <div className="landing-section-heading">
          <span className="public-eyebrow">{text.landingFeaturesTitle}</span>
          <h2>{text.landingTitle}</h2>
        </div>

        <div className="feature-grid">
          <article className="feature-card">
            <span className="feature-icon" aria-hidden="true"><Zap size={18} strokeWidth={1.8} /></span>
            <h3>{text.landingFeature1Title}</h3>
            <p>{text.landingFeature1Text}</p>
          </article>
          <article className="feature-card">
            <span className="feature-icon" aria-hidden="true"><Shield size={18} strokeWidth={1.8} /></span>
            <h3>{text.landingFeature2Title}</h3>
            <p>{text.landingFeature2Text}</p>
          </article>
          <article className="feature-card">
            <span className="feature-icon" aria-hidden="true"><MessageSquare size={18} strokeWidth={1.8} /></span>
            <h3>{text.landingFeature3Title}</h3>
            <p>{text.landingFeature3Text}</p>
          </article>
        </div>
      </section>

      <section className="landing-cta">
        <div>
          <h2>{text.landingCtaTitle}</h2>
          <p>{text.landingSubtitle}</p>
        </div>
        <Link className="button-primary" to="/chat">{text.landingStart}</Link>
      </section>
    </>
  )
}
