import { Link } from 'react-router-dom'
import { useChats } from '../contexts/ChatsContext'
import { useSettings } from '../contexts/SettingsContext'
import { chatStatus } from '../lib/chatStatus'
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
  const pluralRules = new Intl.PluralRules(LOCALES[settings.language])

  function formatMessageCount(count: number) {
    const category = pluralRules.select(count)
    const form = category === 'zero' || category === 'two' ? 'other' : category
    return `${count} ${text.historyMessages[form]}`
  }

  async function deleteChat(id: string) {
    if (!window.confirm(text.historyConfirmDelete)) return

    try {
      await removeConversation(id)
    } catch {
      window.alert(chatStatus[settings.language].removeError)
    }
  }

  function formatDate(value: number) {
    return new Intl.DateTimeFormat(LOCALES[settings.language], {
      dateStyle: 'medium',
      timeStyle: 'short',
    }).format(new Date(value))
  }

  return (
    <section className="history-page">
      <div className="history-heading">
        <div className="settings-heading">
          <h1>{text.historyTitle}</h1>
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
                  {formatMessageCount(conversation.messageCount)}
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
  )
}
