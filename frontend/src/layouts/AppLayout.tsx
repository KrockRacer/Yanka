import { useCallback, useEffect, useRef, useState } from 'react'
import { Menu, PanelLeftOpen } from 'lucide-react'
import { Outlet, useLocation } from 'react-router-dom'
import GuestMigrationDialog from '../components/GuestMigrationDialog'
import Sidebar from '../components/Sidebar'
import { ChatsProvider } from '../contexts/ChatsContext'
import { useSettings } from '../contexts/SettingsContext'
import { useDrawerSwipe } from '../hooks/useDrawerSwipe'
import { useMediaQuery } from '../hooks/useMediaQuery'
import { getUiText } from '../i18n'

const SIDEBAR_COLLAPSED_KEY = 'yanka.sidebar.collapsed.v1'
const DESKTOP_NAV_QUERY = '(min-width: 901px)'
const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])',
].join(', ')

function loadSidebarCollapsed() {
  try {
    return localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === 'true'
  } catch {
    return false
  }
}

export default function AppLayout() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(loadSidebarCollapsed)
  const isDesktopNav = useMediaQuery(DESKTOP_NAV_QUERY)
  const { settings } = useSettings()
  const text = getUiText(settings.language)
  const sidebarRef = useRef<HTMLElement>(null)
  const shellRef = useRef<HTMLElement>(null)
  const { pathname } = useLocation()
  const section = pathname.split('/')[1] || 'chat'
  const previousFocusRef = useRef<HTMLElement | null>(null)
  const restoreFocusRef = useRef(false)
  const effectiveCollapsed = isDesktopNav && sidebarCollapsed

  useEffect(() => {
    try {
      localStorage.setItem(SIDEBAR_COLLAPSED_KEY, String(sidebarCollapsed))
    } catch {
      // The panel still works when storage is unavailable.
    }
  }, [sidebarCollapsed])

  useEffect(() => {
    const media = window.matchMedia(DESKTOP_NAV_QUERY)
    const handleChange = (event: MediaQueryListEvent) => {
      if (event.matches) setMobileMenuOpen(false)
    }

    media.addEventListener('change', handleChange)
    return () => media.removeEventListener('change', handleChange)
  }, [])

  useEffect(() => {
    const handlePopState = () => setMobileMenuOpen(false)
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  const closeMobileMenu = useCallback((restoreFocus = false) => {
    restoreFocusRef.current = restoreFocus
    setMobileMenuOpen(false)
  }, [])

  const openMobileMenu = useCallback(() => {
    const activeElement = document.activeElement
    previousFocusRef.current =
      activeElement instanceof HTMLElement &&
      activeElement !== document.body &&
      activeElement !== document.documentElement
        ? activeElement
        : null
    restoreFocusRef.current = false
    setMobileMenuOpen(true)
  }, [])

  useEffect(() => {
    if (!mobileMenuOpen) return

    const sidebar = sidebarRef.current
    if (!sidebar) return
    const sidebarElement: HTMLElement = sidebar

    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'

    function getFocusable() {
      return Array.from(sidebarElement.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
        (element) => element.getClientRects().length > 0,
      )
    }

    const frame = window.requestAnimationFrame(() => {
      getFocusable()[0]?.focus()
    })

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.preventDefault()
        closeMobileMenu(true)
        return
      }

      if (event.key !== 'Tab') return

      const focusable = getFocusable()
      if (!focusable.length) return

      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      const activeElement = document.activeElement

      if (event.shiftKey) {
        if (activeElement === first || !sidebarElement.contains(activeElement)) {
          event.preventDefault()
          last.focus()
        }
      } else if (activeElement === last || !sidebarElement.contains(activeElement)) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => {
      window.cancelAnimationFrame(frame)
      document.removeEventListener('keydown', handleKeyDown)
      document.body.style.overflow = previousOverflow
    }
  }, [mobileMenuOpen, closeMobileMenu])

  useEffect(() => {
    if (mobileMenuOpen || !restoreFocusRef.current) return

    restoreFocusRef.current = false
    const target = previousFocusRef.current?.isConnected
      ? previousFocusRef.current
      : document.getElementById('mobile-menu-button')
    const frame = window.requestAnimationFrame(() => target?.focus())
    return () => window.cancelAnimationFrame(frame)
  }, [mobileMenuOpen])

  useDrawerSwipe({
    enabled: !isDesktopNav,
    open: mobileMenuOpen,
    shellRef,
    sidebarRef,
    onOpen: openMobileMenu,
    onClose: () => closeMobileMenu(false),
  })

  const toggleSidebar = useCallback(() => {
    setSidebarCollapsed((current) => !current)
  }, [])

  return (
    <ChatsProvider>
      <main
        ref={shellRef}
        className={`app-shell ${effectiveCollapsed ? 'sidebar-collapsed' : ''} ${mobileMenuOpen ? 'drawer-open' : ''}`}
      >
        <Sidebar
          sidebarRef={sidebarRef}
          collapsed={effectiveCollapsed}
          mobileOpen={mobileMenuOpen}
          onNavigate={() => closeMobileMenu(true)}
          onToggle={toggleSidebar}
        />

        <button
          id="mobile-menu-button"
          className="mobile-menu-fab"
          type="button"
          aria-label={text.openMenu}
          aria-expanded={mobileMenuOpen}
          aria-controls="app-sidebar"
          onClick={openMobileMenu}
        >
          <Menu size={22} strokeWidth={1.8} aria-hidden="true" />
        </button>

        {effectiveCollapsed && (
          <button
            className="sidebar-expand-fab"
            type="button"
            onClick={toggleSidebar}
            aria-label={text.expandSidebar}
            title={text.expandSidebar}
            aria-controls="app-sidebar"
            aria-expanded={false}
          >
            <PanelLeftOpen size={19} strokeWidth={1.8} aria-hidden="true" />
          </button>
        )}

        <button
          className="mobile-sidebar-backdrop"
          type="button"
          tabIndex={-1}
          aria-hidden={!mobileMenuOpen}
          aria-label={text.closeMenu}
          onClick={() => closeMobileMenu(true)}
        />

        <section
          key={section}
          className="chat-panel"
          inert={mobileMenuOpen}
          aria-hidden={mobileMenuOpen || undefined}
        >
          <Outlet />
        </section>

        <GuestMigrationDialog />
      </main>
    </ChatsProvider>
  )
}
