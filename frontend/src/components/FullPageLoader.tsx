import { useSettings } from '../contexts/SettingsContext'
import { getPageText } from '../i18n.pages'

export default function FullPageLoader() {
  const { settings, effectiveDark } = useSettings()
  const text = getPageText(settings.language)

  return (
    <div className="full-loader" role="status" aria-live="polite">
      <img src={effectiveDark ? '/Yanka_logo_white.png' : '/Yanka_logo.png'} alt="" />
      <span>{text.authLoading}</span>
      <i aria-hidden="true" />
    </div>
  )
}
