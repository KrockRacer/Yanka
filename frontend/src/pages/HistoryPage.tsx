import { Link } from 'react-router-dom'
import AppTopbar from '../components/AppTopbar'
import { useChats } from '../contexts/ChatsContext'
import { useSettings } from '../contexts/SettingsContext'
import { getPageText } from '../i18n.pages'

const LOCALES = {
  be: 'be-BY',
  ru: 'ru-RU',
  en: 'en-US',
} as const

export default function HistoryPage() {
  const { conversations, loading, error, refresh, removeConversation } = useChats()
  const { settings } = useSettings()
  const text = getPageText(settings.language)

  async function deleteChat(id: string) {
    if (!window.confirm(text.historyConfirmDelete)) return

    try {
      await removeConversation(id)
    } catch {
      window.alert(text.errors.generic)
    }
  }

  function formatDate(value: number) {
    return new Intl.DateTimeFormat(LOCALES[settings.language], {
      dateStyle: 'medium',
      timeStyle: 'short',
    }).format(new Date(value))
  }

  return (
    <>
      <AppTopbar title={text.historyTitle} />

      <section className="history-page">
        <div className="history-heading">
          <div className="settings-heading">
            <p className="eyebrow">{text.navHistory}</p>
            <h1>{text.historyTitle}</h1>
            <p>{text.historySubtitle}</p>
          </div>
          <Link className="button-primary" to="/chat">{text.historyNewChat}</Link>
        </div>

        {loading ? (
          <div className="history-loading" role="status">
            <span />
            <span />
            <span />
          </div>
        ) : error ? (
          <div className="history-empty">
            <h2>{text.errors.generic}</h2>
            <button className="button-secondary" onClick={() => void refresh()}>
              {text.historyRetry}
            </button>
          </div>
        ) : conversations.length === 0 ? (
          <div className="history-empty">
            <span aria-hidden="true">◷</span>
            <h2>{text.historyEmpty}</h2>
            <Link className="button-secondary" to="/chat">{text.historyNewChat}</Link>
          </div>
        ) : (
          <div className="history-grid">
            {conversations.map((conversation) => (
              <article className="history-card" key={conversation.id}>
                <Link className="history-card-main" to={`/chat/${conversation.id}`}>
                  <span className="history-card-date">{formatDate(conversation.updatedAt)}</span>
                  <h2>{conversation.title || text.chatNew}</h2>
                  <p>
                    {conversation.messages.length} {text.historyMessages}
                  </p>
                </Link>
                <div className="history-card-actions">
                  <Link to={`/chat/${conversation.id}`}>{text.historyOpen}</Link>
                  <button type="button" onClick={() => void deleteChat(conversation.id)}>
                    {text.historyDelete}
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </>
  )
}
