import { useEffect, useRef, useState } from 'react'
import { privacy } from '../lib/privacy'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import LanguageSwitch from '../components/LanguageSwitch'
import Zorka from '../components/Zorka'
import { useAuth } from '../contexts/AuthContext'
import { useSettings } from '../contexts/SettingsContext'
import { getUiText } from '../i18n'
import { getPageText } from '../i18n.pages'

export default function PublicLayout() {
  const [menuOpen, setMenuOpen] = useState(false)
  const { user, displayName } = useAuth()
  const { settings } = useSettings()
  const text = getPageText(settings.language)
  const uiText = getUiText(settings.language)
  const initial = (displayName || user?.email || 'Я').slice(0, 1).toUpperCase()
  const signedInUser = user && !user.isAnonymous ? user : null
  const { pathname } = useLocation()
  const menuRef = useRef<HTMLDivElement>(null)
  const menuButtonRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const media = window.matchMedia('(max-width: 760px)')
    const handleChange = (event: MediaQueryListEvent) => {
      if (!event.matches) setMenuOpen(false)
    }

    media.addEventListener('change', handleChange)
    return () => media.removeEventListener('change', handleChange)
  }, [])

  useEffect(() => {
    const handlePopState = () => setMenuOpen(false)
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  useEffect(() => {
    if (!menuOpen) return

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      setMenuOpen(false)
      menuButtonRef.current?.focus()
    }

    function handlePointerDown(event: PointerEvent) {
      const target = event.target
      if (!(target instanceof Node)) return
      if (menuRef.current?.contains(target) || menuButtonRef.current?.contains(target)) return
      setMenuOpen(false)
    }

    document.addEventListener('keydown', handleKeyDown)
    document.addEventListener('pointerdown', handlePointerDown)
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      document.removeEventListener('pointerdown', handlePointerDown)
    }
  }, [menuOpen])

  return (
    <div className="public-shell">
      <header className="public-header">
        <Link className="public-brand" to="/">
          <Zorka size={44} />
          <span>Янка</span>
        </Link>

        <nav className="public-nav" aria-label={text.navHome}>
          <NavLink to="/chat">{text.navChat}</NavLink>
          <NavLink to="/about">{text.navAbout}</NavLink>
        </nav>

        <div className="public-actions">
          <LanguageSwitch />
          {signedInUser ? (
            <Link className="public-avatar" to="/settings/profile" title={text.navProfile}>
              {initial}
            </Link>
          ) : (
            <>
              <Link className="public-link" to="/login">{text.navLogin}</Link>
              <Link className="public-button" to="/register">{text.navRegister}</Link>
            </>
          )}
          <button
            ref={menuButtonRef}
            className="public-menu-button"
            type="button"
            aria-label={menuOpen ? uiText.closeMenu : uiText.openMenu}
            aria-expanded={menuOpen}
            aria-controls="public-mobile-menu"
            onClick={() => setMenuOpen((open) => !open)}
          >
            <span />
            <span />
            <span />
          </button>
        </div>

        {menuOpen && (
          <div className="public-mobile-menu" id="public-mobile-menu" ref={menuRef}>
            <nav className="public-mobile-links" aria-label={text.navHome}>
              <NavLink to="/chat" onClick={() => setMenuOpen(false)}>{text.navChat}</NavLink>
              <NavLink to="/about" onClick={() => setMenuOpen(false)}>{text.navAbout}</NavLink>
            </nav>
            <div className="public-mobile-account">
              {signedInUser ? (
                <>
                  <Link to="/settings/profile" onClick={() => setMenuOpen(false)}>{text.navProfile}</Link>
                  <Link to="/settings" onClick={() => setMenuOpen(false)}>{text.navSettings}</Link>
                </>
              ) : (
                <>
                  <Link to="/login" onClick={() => setMenuOpen(false)}>{text.navLogin}</Link>
                  <Link to="/register" onClick={() => setMenuOpen(false)}>{text.navRegister}</Link>
                </>
              )}
            </div>
            <LanguageSwitch className="public-mobile-language" />
          </div>
        )}
      </header>

      <main key={pathname} className="public-main">
        <Outlet />
      </main>

      <footer className="public-footer">
        <div>
          <strong>{text.footerRights}</strong>
          <span>{text.footerNote}</span>
        </div>
        <nav aria-label={text.navHome}>
          <Link to="/chat">{text.navChat}</Link>
          <Link to="/about">{text.navAbout}</Link>
          <Link to="/settings">{text.navSettings}</Link>
          <Link to="/privacy">{privacy[settings.language].title}</Link>
          {signedInUser ? (
            <Link to="/settings/profile">{text.navProfile}</Link>
          ) : (
            <>
              <Link to="/login">{text.navLogin}</Link>
              <Link to="/register">{text.navRegister}</Link>
            </>
          )}
        </nav>
      </footer>
    </div>
  )
}
