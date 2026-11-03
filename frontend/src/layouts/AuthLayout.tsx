import { Link, Outlet, useLocation } from 'react-router-dom'
import LanguageSwitch from '../components/LanguageSwitch'
import Zorka from '../components/Zorka'
import { useSettings } from '../contexts/SettingsContext'
import { getPageText } from '../i18n.pages'

export default function AuthLayout() {
  const { settings } = useSettings()
  const text = getPageText(settings.language)
  const { pathname } = useLocation()

  return (
    <div className="auth-shell">
      <aside className="auth-brand-panel">
        <Link className="auth-brand" to="/">
          <Zorka size={48} />
          <span>Янка</span>
        </Link>

        <div className="auth-brand-copy">
          <span className="auth-brand-eyebrow">{text.landingEyebrow}</span>
          <h1>{text.authBrandQuote}</h1>
          <p>{text.authBrandText}</p>
        </div>

        <Link className="auth-home-link" to="/">
          ← {text.navHome}
        </Link>
      </aside>

      <main className="auth-main">
        <div className="auth-toolbar">
          <LanguageSwitch />
        </div>
        <div className="auth-card" key={pathname}>
          <Outlet />
        </div>
      </main>
    </div>
  )
}
