import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App.tsx'
import { AuthProvider } from './contexts/AuthContext'
import { SettingsProvider } from './contexts/SettingsContext'
import { checkService, isFirebaseConfigured } from './firebase'
import { loadSettings } from './lib/settings'
import { getPageText } from './i18n.pages'
import './index.css'
import './privacy.css'

const root = createRoot(document.getElementById('root')!)

async function start() {
  if (isFirebaseConfigured) {
    root.render(<div className="full-loader" role="status">{getPageText(loadSettings().language).authLoading}</div>)
    try {
      await checkService()
    } catch {
      const language = loadSettings().language
      const [message, retry] = {
        be: ['Не ўдалося пацвердзіць базу даных. Праверце злучэнне і налады сервера.', 'Паўтарыць'],
        ru: ['Не удалось подтвердить базу данных. Проверьте соединение и настройки сервера.', 'Повторить'],
        en: ['Could not verify the database. Check the connection and server configuration.', 'Retry'],
      }[language]
      root.render(<main role="alert" lang={language} className="privacy-page">
        <p>{message}</p><button className="button-primary" onClick={() => void start()}>{retry}</button>
      </main>)
      return
    }
  }
  root.render(
    <StrictMode>
      <BrowserRouter>
        <AuthProvider>
          <SettingsProvider>
            <App />
          </SettingsProvider>
        </AuthProvider>
      </BrowserRouter>
    </StrictMode>,
  )
}

void start()
