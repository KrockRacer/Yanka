import type { RefObject } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import {
  ChevronLeft,
  History,
  LogOut,
  MessageSquare,
  Plus,
  Settings,
  X,
} from 'lucide-react'
import Zorka from './Zorka'
import { useAuth } from '../contexts/AuthContext'
import { useChats } from '../contexts/ChatsContext'
import { useSettings } from '../contexts/SettingsContext'
import { getUiText, storageText } from '../i18n'
import { chatStatus } from '../lib/chatStatus'
import { getPageText } from '../i18n.pages'

type Props = {
  sidebarRef: RefObject<HTMLElement | null>
  collapsed: boolean
  mobileOpen: boolean
  onNavigate: () => void
  onToggle: () => void
}

export default function Sidebar({
  sidebarRef,
  collapsed,
  mobileOpen,
  onNavigate,
  onToggle,
}: Props) {
  const { user, displayName, signOutUser } = useAuth()
  const { conversations, removeConversation, saves, loading, error, refresh } = useChats()
  const { settings } = useSettings()
  const navigate = useNavigate()
  const location = useLocation()
  const text = getUiText(settings.language)
  const pageText = getPageText(settings.language)
  const initial = (displayName || user?.email || 'Я').slice(0, 1).toUpperCase()
  const signedInUser = user && !user.isAnonymous ? user : null

  const storage = storageText[settings.language]
  const states = new Set(saves.values())
  const chatSync = states.has('failed') ? storage.failedChats
    : states.has('saving') ? storage.savingChats
      : loading ? storage.loadingChats : ''

  function go(path: string) {
    onNavigate()
    navigate(path)
  }

  async function deleteChat(id: string) {
    if (!window.confirm(pageText.chatDeleteConfirm)) return

    try {
      await removeConversation(id)
      if (location.pathname === `/chat/${id}`) go('/chat')
    } catch {
      window.alert(chatStatus[settings.language].removeError)
    }
  }

  async function logout() {
    try {
      await signOutUser()
      onNavigate()
      navigate('/')
    } catch {
      window.alert(pageText.errors.generic)
    }
  }

  return (
    <aside
      ref={sidebarRef}
      id="app-sidebar"
      className={`sidebar ${mobileOpen ? 'mobile-open' : ''} ${collapsed ? 'collapsed' : ''}`}
      aria-label={pageText.navChat}
      aria-hidden={collapsed && !mobileOpen}
      inert={collapsed && !mobileOpen}
    >
      <div className="sidebar-head">
        <Link className="brand" to="/" onClick={onNavigate}>
          <Zorka className="brand-logo" size={56} />
          <span>{text.brand}</span>
        </Link>
        <button
          className="sidebar-collapse"
          type="button"
          onClick={onToggle}
          aria-label={text.collapseSidebar}
          title={text.collapseSidebar}
          aria-controls="app-sidebar"
          aria-expanded={!collapsed}
        >
          <ChevronLeft size={18} strokeWidth={1.8} aria-hidden="true" />
        </button>
      </div>

      <button className="new-chat" onClick={() => go('/chat')}>
        <Plus size={18} strokeWidth={1.8} aria-hidden="true" /> {text.newChat}
      </button>

      <div className="sidebar-label">
        <Link to="/settings/chat" onClick={onNavigate} title={storage.manage}>
          {signedInUser ? storage.account : storage.device}
        </Link>
        <span role="status">{chatSync}</span>
        {error && !loading && (
          <button type="button" onClick={() => void refresh()}>{storage.chatError} · {text.retry}</button>
        )}
      </div>

      <div className="chat-history">
        {conversations.map((chat) => (
          <div
            className={`history-item ${location.pathname === `/chat/${chat.id}` ? 'active' : ''}`}
            key={chat.id}
          >
            <button
              className="history-select"
              onClick={() => go(`/chat/${chat.id}`)}
              title={chat.title || text.newChat}
              aria-label={chat.title || text.newChat}
            >
              <span className="history-icon" aria-hidden="true">
                <MessageSquare size={18} strokeWidth={1.8} />
              </span>
              <span className="history-title">{chat.title || text.newChat}</span>
            </button>

            <button
              className="history-delete"
              onClick={() => void deleteChat(chat.id)}
              title={text.deleteChat}
              aria-label={`${text.deleteChat}: ${chat.title || text.newChat}`}
            >
              <X size={14} strokeWidth={2} aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>

      <div className="sidebar-spacer" />

      <nav className="sidebar-links" aria-label={pageText.navChat}>
        <Link
          className={`settings-nav ${location.pathname === '/history' ? 'active' : ''}`}
          to="/history"
          onClick={onNavigate}
        >
          <span className="settings-nav-icon" aria-hidden="true"><History size={18} strokeWidth={1.8} /></span>
          <span>{signedInUser ? pageText.navHistory : storage.signIn}</span>
        </Link>
        <Link
          className={`settings-nav ${location.pathname.startsWith('/settings') ? 'active' : ''}`}
          to="/settings"
          onClick={onNavigate}
        >
          <span className="settings-nav-icon" aria-hidden="true"><Settings size={18} strokeWidth={1.8} /></span>
          <span>{text.settings}</span>
        </Link>
      </nav>

      {signedInUser ? (
        <div className="sidebar-account">
          <Link className="sidebar-account-main" to="/settings/profile" onClick={onNavigate}>
            <span className="sidebar-avatar" aria-hidden="true">{initial}</span>
            <span className="sidebar-account-copy">
              <strong>{displayName || pageText.navProfile}</strong>
              <small>{signedInUser.email}</small>
            </span>
          </Link>
          <button className="sidebar-logout" onClick={() => void logout()} title={pageText.navLogout}>
            <LogOut size={16} strokeWidth={1.8} aria-hidden="true" />
          </button>
        </div>
      ) : (
        <div className="sidebar-guest">
          <Link className="sidebar-login" to="/login" onClick={onNavigate}>
            {pageText.navLogin}
          </Link>
          <Link className="sidebar-register" to="/register" onClick={onNavigate}>
            {pageText.navRegister}
          </Link>
        </div>
      )}
    </aside>
  )
}
