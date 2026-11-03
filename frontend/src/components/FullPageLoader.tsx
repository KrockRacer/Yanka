import Zorka from './Zorka'
import { useSettings } from '../contexts/SettingsContext'
import { getPageText } from '../i18n.pages'

export default function FullPageLoader() {
  const { settings } = useSettings()
  const text = getPageText(settings.language)

  return (
    <div className="full-loader" role="status" aria-live="polite">
      <Zorka size={46} />
      <span>{text.authLoading}</span>
      <i aria-hidden="true" />
    </div>
  )
}
