import type { Language } from '../i18n'

export type AppSettings = {
  version: number
  theme: 'system' | 'light' | 'dark'
  textSize: 'small' | 'medium' | 'large'
  animations: boolean
  language: Language
  customColor: string
  accentColor: 'default' | 'blue' | 'green' | 'yellow' | 'pink' | 'orange' | 'purple' | 'red' | 'black' | 'custom'
}

export type PresetAccentColor = Exclude<AppSettings['accentColor'], 'custom' | 'default'>

export const SETTINGS_KEY = 'yanka.settings.v1'
export const SETTINGS_SCHEMA_VERSION = 2

export const DEFAULT_SETTINGS: AppSettings = {
  version: SETTINGS_SCHEMA_VERSION,
  theme: 'system',
  textSize: 'medium',
  animations: true,
  language: 'be',
  accentColor: 'yellow',
  customColor: '#315efb',
}

export const PRESET_ACCENT_COLORS: PresetAccentColor[] = [
  'yellow', 'orange', 'red', 'pink', 'purple', 'blue', 'green', 'black',
]

export const ACCENT_COLORS: Record<AppSettings['accentColor'], string> = {
  default: '#eab308',
  custom: '#315efb',
  blue: '#315efb',
  green: '#00a884',
  yellow: '#eab308',
  pink: '#ec4899',
  orange: '#f97316',
  purple: '#a855f7',
  red: '#dc2626',
  black: '#171a1f',
}

function hexToRgb(hex: string) {
  const value = hex.replace('#', '')
  const number = Number.parseInt(value, 16)
  return {
    r: (number >> 16) & 255,
    g: (number >> 8) & 255,
    b: number & 255,
  }
}

function relativeLuminance({ r, g, b }: { r: number; g: number; b: number }) {
  const channels = [r, g, b].map((channel) => {
    const value = channel / 255
    return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
}

export function getAccentContrast(hex: string): string {
  const luminance = relativeLuminance(hexToRgb(hex))
  const whiteContrast = 1.05 / (luminance + 0.05)
  const blackContrast = (luminance + 0.05) / 0.05
  return whiteContrast >= blackContrast ? '#ffffff' : '#17191d'
}

function isLanguage(value: unknown): value is Language {
  return value === 'be' || value === 'ru' || value === 'en'
}

export function normalizeSettings(value: unknown): AppSettings {
  const settings = value && typeof value === 'object' ? value as Partial<AppSettings> : {}
  const accentColor = settings.accentColor === 'default' ? 'yellow' : settings.accentColor

  return {
    version: SETTINGS_SCHEMA_VERSION,
    theme: settings.theme === 'dark' || settings.theme === 'light' ? settings.theme : 'system',
    textSize:
      settings.textSize === 'small' || settings.textSize === 'large'
        ? settings.textSize
        : 'medium',
    animations: settings.animations !== false,
    language: isLanguage(settings.language) ? settings.language : 'be',
    customColor:
      typeof settings.customColor === 'string' && /^#[0-9a-fA-F]{6}$/.test(settings.customColor)
        ? settings.customColor
        : '#315efb',
    accentColor:
      PRESET_ACCENT_COLORS.includes(accentColor as PresetAccentColor) ||
      accentColor === 'custom'
        ? accentColor as AppSettings['accentColor']
        : 'yellow',
  }
}

export function loadSettings(): AppSettings {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY)
    if (raw) return normalizeSettings(JSON.parse(raw))
  } catch {
    // Use defaults if local storage is unavailable or invalid.
  }

  return { ...DEFAULT_SETTINGS }
}

export function saveSettingsLocal(settings: AppSettings): void {
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings))
  } catch {
    // Storage can be unavailable or full; the app still keeps settings in memory.
  }
}

export function getPresetAccentValue(color: PresetAccentColor): string {
  return ACCENT_COLORS[color]
}

export function getAccentValue(settings: AppSettings): string {
  if (settings.accentColor === 'custom') return settings.customColor
  const color = settings.accentColor === 'default' ? 'yellow' : settings.accentColor
  return getPresetAccentValue(color)
}

export function applySettingsToDocument(settings: AppSettings, effectiveDark: boolean): void {
  const accent = getAccentValue(settings)
  document.documentElement.dataset.theme = effectiveDark ? 'dark' : 'light'
  document.documentElement.lang = settings.language
  document.documentElement.dataset.textSize = settings.textSize
  document.documentElement.dataset.animations = String(settings.animations)
  document.documentElement.style.setProperty('--accent-color', accent)
  document.documentElement.style.setProperty('--accent-contrast', getAccentContrast(accent))
}
