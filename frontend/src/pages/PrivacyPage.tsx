import { Link } from 'react-router-dom'
import { useSettings } from '../contexts/SettingsContext'
import { serviceFeatures } from '../firebase'
import { getUiText } from '../i18n'
import { rememberGuestChats } from '../lib/conversations/localStore'
import { privacy } from '../lib/privacy'

export default function PrivacyPage() {
  const { settings } = useSettings()
  const t = privacy[settings.language]
  return (
    <article className="privacy-page">
      <h1>{t.title}</h1>
      <p>{t.model} {t.context}</p>
      <p>{serviceFeatures ? serviceFeatures.knowledge_enabled ? t.wiki : t.wikiOff : t.unknown}
        {' '}{serviceFeatures && (serviceFeatures.language_rules_enabled ? t.rules : t.rulesOff)}</p>
      <p>{rememberGuestChats() ? t.tab : t.guest} {t.details}</p>
      <p>{t.cloud} {t.remove}</p>
      <p>{t.retention}</p>
      <Link to="/settings/chat">{getUiText(settings.language).settings}</Link>
    </article>
  )
}
