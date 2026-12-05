import { useState } from 'react'
import ModalDialog from './ModalDialog'
import { useAuth } from '../contexts/AuthContext'
import { useChats } from '../contexts/ChatsContext'
import { useSettings } from '../contexts/SettingsContext'
import { getPageText } from '../i18n.pages'

export default function GuestMigrationDialog() {
  const { user } = useAuth()
  const {
    migrationAvailable,
    migrationRunning,
    migrateLocalConversations,
    dismissMigration,
  } = useChats()
  const { settings } = useSettings()
  const [error, setError] = useState('')
  const text = getPageText(settings.language)

  if (!user || !migrationAvailable) return null

  async function migrate() {
    setError('')

    try {
      await migrateLocalConversations()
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
        <p id="migration-description">{text.migrationText}</p>
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="modal-actions">
          <button type="button" className="button-secondary" onClick={dismissMigration} disabled={migrationRunning}>
            {text.migrationDecline}
          </button>
          <button
            type="button"
            className="button-primary"
            disabled={migrationRunning}
            onClick={() => void migrate()}
          >
            {migrationRunning ? text.migrationRunning : text.migrationAccept}
          </button>
        </div>
    </ModalDialog>
  )
}
