import { useState } from 'react'
import { readLocalConversations, readLegacyArchive } from '../lib/conversations/localStore'
import { privacy } from '../lib/privacy'
import ModalDialog from './ModalDialog'
import { useAuth } from '../contexts/AuthContext'
import { useChats } from '../contexts/ChatsContext'
import { useSettings } from '../contexts/SettingsContext'
import { getPageText } from '../i18n.pages'

export default function GuestMigrationDialog() {
  const { migrationAvailable, legacyMigration } = useChats()
  return migrationAvailable ? <Picker key={String(legacyMigration)} /> : null
}

function Picker() {
  const { user } = useAuth()
  const {
    legacyMigration,
    migrationRunning,
    migrateLocalConversations,
    dismissMigration,
  } = useChats()
  const { settings } = useSettings()
  const [error, setError] = useState('')
  const text = getPageText(settings.language)

  const copy = privacy[settings.language]
  const [selected, setSelected] = useState<Set<string>>(new Set())
  if (!user) return null
  const chats = legacyMigration ? readLegacyArchive() : readLocalConversations()

  async function migrate() {
    setError('')

    try {
      await migrateLocalConversations(selected)
    } catch {
      setError(text.errors.generic)
    }
  }

  return (
    <ModalDialog
      labelledBy="migration-title"
      describedBy="migration-description"
      onDismiss={dismissMigration}
      busy={migrationRunning}
    >
        <h2 id="migration-title">{text.migrationTitle}</h2>
        <p id="migration-description">{legacyMigration ? copy.archiveInfo : copy.select}</p>
        <p><strong>{user.email || user.displayName || user.uid}</strong></p>
        <div className="migration-options">
          {chats.map(chat => (
            <label key={chat.id}>
              <input type="checkbox" checked={selected.has(chat.id)} disabled={migrationRunning}
                onChange={event => {
                  const next = new Set(selected)
                  if (event.target.checked) next.add(chat.id)
                  else next.delete(chat.id)
                  setSelected(next)
                }} />
              <span>{chat.title || chat.messages[0]?.content.slice(0, 70) || chat.id}</span>
            </label>
          ))}
        </div>
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="modal-actions">
          <button type="button" className="button-secondary" onClick={dismissMigration} disabled={migrationRunning}>
            {text.migrationDecline}
          </button>
          <button
            type="button"
            className="button-primary"
            disabled={migrationRunning || !chats.some(chat => selected.has(chat.id))}
            onClick={() => void migrate()}
          >
            {migrationRunning ? text.migrationRunning : text.migrationAccept}
          </button>
        </div>
    </ModalDialog>
  )
}
