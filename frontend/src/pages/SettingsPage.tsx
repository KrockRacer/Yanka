import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import AppTopbar from '../components/AppTopbar'
import { useAuth } from '../contexts/AuthContext'
import { useSettings } from '../contexts/SettingsContext'
import { getUiText } from '../i18n'
import { getPageText } from '../i18n.pages'
import {
  getPresetAccentValue,
  PRESET_ACCENT_COLORS,
} from '../lib/settings'

export default function SettingsPage() {
  const { settings, updateSettings, effectiveDark } = useSettings()
  const { user, displayName } = useAuth()
  const navigate = useNavigate()
  const [openSettingsMenu, setOpenSettingsMenu] = useState<'language' | 'textSize' | null>(null)
  const t = getUiText(settings.language)
  const pageText = getPageText(settings.language)

  return (
    <>
      <AppTopbar title={t.settings} />

      <section className="settings-page" aria-labelledby="settings-title">
        <div className="settings-heading">
          <p className="eyebrow">{t.personalize}</p>
          <h1 id="settings-title">{t.settings}</h1>
          <p>{t.appearance}</p>
        </div>

        {user && (
          <div className="settings-account-card">
            <div>
              <strong>{displayName || pageText.navProfile}</strong>
              <span>{user.email}</span>
            </div>
            <Link to="/profile">{pageText.navProfile}</Link>
          </div>
        )}

        <div className="settings-card">
          <div className="settings-row">
            <div className="settings-copy">
              <strong>{t.mode}</strong>
              <span>{t.themeDescription}</span>
            </div>
            <div className="settings-theme-options" role="group" aria-label={t.mode}>
              <button className={settings.theme === 'system' ? 'selected' : ''} onClick={() => updateSettings({ theme: 'system' })}>
                <span className="theme-preview theme-preview-system" aria-hidden="true" />
                <span>{t.system}</span>
              </button>
              <button className={settings.theme === 'light' ? 'selected' : ''} onClick={() => updateSettings({ theme: 'light' })}>
                <span className="theme-preview theme-preview-light" aria-hidden="true" />
                <span>{t.light}</span>
              </button>
              <button className={settings.theme === 'dark' ? 'selected' : ''} onClick={() => updateSettings({ theme: 'dark' })}>
                <span className="theme-preview theme-preview-dark" aria-hidden="true" />
                <span>{t.dark}</span>
              </button>
            </div>
          </div>

          <div className="settings-divider" />

          <div className="settings-row">
            <div className="settings-copy">
              <strong>{t.language}</strong>
              <span>{t.languageDescription}</span>
            </div>
            <div className={`settings-dropdown ${openSettingsMenu === 'language' ? 'open' : ''}`}>
              <button type="button" className="settings-dropdown-trigger" aria-label={t.language} aria-haspopup="listbox" aria-expanded={openSettingsMenu === 'language'} onClick={() => setOpenSettingsMenu(openSettingsMenu === 'language' ? null : 'language')}>
                <span>{settings.language === 'be' ? 'Беларуская' : settings.language === 'ru' ? 'Русский' : 'English'}</span><svg viewBox="0 0 20 20" aria-hidden="true"><path d="m5 7 5 5 5-5" /></svg>
              </button>
              {openSettingsMenu === 'language' && <><button type="button" className="dropdown-dismiss" aria-label={t.closeMenu} onClick={() => setOpenSettingsMenu(null)} /><div className="settings-dropdown-menu" role="listbox" aria-label={t.language}>{([{ value: 'be', label: 'Беларуская' }, { value: 'ru', label: 'Русский' }, { value: 'en', label: 'English' }] as const).map((option) => <button type="button" role="option" aria-selected={settings.language === option.value} className={`settings-dropdown-option ${settings.language === option.value ? 'selected' : ''}`} key={option.value} onClick={() => { updateSettings({ language: option.value }); setOpenSettingsMenu(null) }}>{option.label}{settings.language === option.value && <span className="dropdown-check">✓</span>}</button>)}</div></>}
            </div>
          </div>

          <div className="settings-divider" />

          <div className="settings-row settings-accent-row">
            <div className="settings-copy">
              <strong>{t.accent}</strong>
              <span>{t.accentDescription}</span>
            </div>
            <div className="accent-options" role="group" aria-label={t.accent}>
              {PRESET_ACCENT_COLORS.map((color) => (
                <button key={color} type="button" className={`accent-option ${settings.accentColor === color ? 'selected' : ''}`} onClick={() => updateSettings({ accentColor: color })} aria-label={t[color === 'default' ? 'defaultColor' : color]} title={t[color === 'default' ? 'defaultColor' : color]}>
                  <span style={{ backgroundColor: getPresetAccentValue(color, effectiveDark) }} />
                  {t[color === 'default' ? 'defaultColor' : color]}
                </button>
              ))}
              <label className="accent-custom" title={t.customColor}>
                {t.customColor}
                <input type="color" aria-label={t.customColor} value={settings.customColor} onChange={(event) => updateSettings({ accentColor: 'custom', customColor: event.target.value })} />
              </label>
            </div>
          </div>

          <div className="settings-divider" />

          <div className="settings-row">
            <div className="settings-copy">
              <strong>{t.textSize}</strong>
              <span>{t.textSizeDescription}</span>
            </div>
            <div className={`settings-dropdown ${openSettingsMenu === 'textSize' ? 'open' : ''}`}>
              <button type="button" className="settings-dropdown-trigger" aria-label={t.textSize} aria-haspopup="listbox" aria-expanded={openSettingsMenu === 'textSize'} onClick={() => setOpenSettingsMenu(openSettingsMenu === 'textSize' ? null : 'textSize')}>
                <span>{settings.textSize === 'small' ? t.small : settings.textSize === 'medium' ? t.medium : t.large}</span><svg viewBox="0 0 20 20" aria-hidden="true"><path d="m5 7 5 5 5-5" /></svg>
              </button>
              {openSettingsMenu === 'textSize' && <><button type="button" className="dropdown-dismiss" aria-label={t.closeMenu} onClick={() => setOpenSettingsMenu(null)} /><div className="settings-dropdown-menu" role="listbox" aria-label={t.textSize}>{([{ value: 'small', label: t.small }, { value: 'medium', label: t.medium }, { value: 'large', label: t.large }] as const).map((option) => <button type="button" role="option" aria-selected={settings.textSize === option.value} className={`settings-dropdown-option ${settings.textSize === option.value ? 'selected' : ''}`} key={option.value} onClick={() => { updateSettings({ textSize: option.value }); setOpenSettingsMenu(null) }}><span>{option.label}<small className="text-size-preview">Aa</small></span>{settings.textSize === option.value && <span className="dropdown-check">✓</span>}</button>)}</div></>}
            </div>
          </div>

          <div className="settings-divider" />

          <div className="settings-row">
            <div className="settings-copy">
              <strong>{t.animations}</strong>
              <span>{t.animationsDescription}</span>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={settings.animations}
              aria-label={t.animations}
              className={`settings-switch ${settings.animations ? 'on' : ''}`}
              onClick={() => updateSettings({ animations: !settings.animations })}
            ><span /></button>
          </div>
        </div>

        <p className="settings-footnote">{t.local}</p>
        <button className="settings-back" onClick={() => navigate('/chat')}>{t.back}</button>
      </section>
    </>
  )
}
