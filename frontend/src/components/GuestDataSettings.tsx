import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { useSettings } from '../contexts/SettingsContext'
import { useChats } from '../contexts/ChatsContext'
import { getPageText } from '../i18n.pages'
import { privacy } from '../lib/privacy'
import {
  clearLocalConversations, clearLegacyArchive, hasLocalConversations, readLegacyArchive,
  rememberGuestChats, setRememberGuestChats,
} from '../lib/conversations/localStore'

export default function GuestDataSettings() {
  const { settings } = useSettings()
  const { user } = useAuth()
  const { showMigration, refresh } = useChats()
  const [saved, setSaved] = useState(rememberGuestChats)
  const [message, setMessage] = useState('')
  const t = privacy[settings.language]
  const signedIn = user && !user.isAnonymous
  const error = getPageText(settings.language).errors.generic

  function clear(legacy: boolean) {
    if (!window.confirm(legacy ? t.eraseConfirm : t.confirm)) return
    try {
      if (legacy) clearLegacyArchive()
      else {
        clearLocalConversations()
        setSaved(false)
        if (!signedIn) void refresh()
      }
      setMessage(t.cleared)
    } catch { setMessage(error) }
  }

  return (
    <section className="pref-card guest-data" aria-labelledby="guest-data-title">
      <h3 id="guest-data-title"><Link to="/privacy">{t.title}</Link></h3>
      {!signedIn && <label>
        <input type="checkbox" checked={saved} onChange={event => {
          try {
            setRememberGuestChats(event.target.checked)
            setSaved(event.target.checked)
            setMessage('')
          } catch { setMessage(error) }
        }} /> {t.remember}
      </label>}
      <div>
        {signedIn && hasLocalConversations() && (
          <button type="button" className="button-secondary" onClick={() => showMigration(false)}>{t.copy}</button>
        )}
        <button type="button" className="button-secondary" onClick={() => clear(false)}>{t.clear}</button>
        {signedIn && <button type="button" className="button-secondary" onClick={() => {
          try {
            if (readLegacyArchive().length) showMigration(true)
            else setMessage(t.empty)
          } catch { setMessage(error) }
        }}>{t.archive}</button>}
        <button type="button" className="button-secondary" onClick={() => clear(true)}>{t.erase}</button>
      </div>
      {message && <p role="status">{message}</p>}
    </section>
  )
}
