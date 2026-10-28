import { useOutletContext } from 'react-router-dom'
import { useSettings } from '../contexts/SettingsContext'
import { getUiText } from '../i18n'

type AppLayoutContext = {
  openMobileMenu: () => void
  mobileMenuOpen: boolean
  sidebarCollapsed: boolean
  toggleSidebar: () => void
}

export default function AppTopbar({
  title,
  modelName,
}: {
  title?: string
  modelName?: string | null
}) {
  const context = useOutletContext<AppLayoutContext>()
  const { settings, effectiveDark } = useSettings()
  const text = getUiText(settings.language)
  const logoSrc = effectiveDark ? '/Yanka_logo_white.png' : '/Yanka_logo.png'

  return (
    <header className="topbar">
      <button
        id="mobile-menu-button"
        className="mobile-menu-button"
        type="button"
        aria-label={text.openMenu}
        aria-expanded={context.mobileMenuOpen}
        aria-controls="app-sidebar"
        onClick={context.openMobileMenu}
      >
        <span />
        <span />
        <span />
      </button>

      {context.sidebarCollapsed && (
        <button
          className="sidebar-expand-button"
          type="button"
          onClick={context.toggleSidebar}
          aria-label={text.expandSidebar}
          title={text.expandSidebar}
          aria-controls="app-sidebar"
          aria-expanded={false}
        >
          <span aria-hidden="true">›</span>
        </button>
      )}

      <div className="mobile-brand">
        <img className="brand-logo" src={logoSrc} alt="" />
        <strong>{text.brand}</strong>
      </div>

      {typeof modelName !== 'undefined' ? (
        <div className="model-status" title={modelName ?? text.modelPending}>
          <span className="status-dot" />
          <span>{modelName ?? text.modelPending}</span>
        </div>
      ) : (
        <div className="topbar-title">{title}</div>
      )}
    </header>
  )
}
