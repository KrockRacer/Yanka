import type { Language } from '../i18n'

export const RESPONSE_LANGUAGES = ['be', 'ru'] as const
type ResponseLanguage = (typeof RESPONSE_LANGUAGES)[number]

export type AppSettings = {
  version: number
  theme: 'system' | 'light' | 'dark'
  textSize: 'small' | 'medium' | 'large'
  animations: boolean
  language: Language
  responseLanguage: ResponseLanguage
  customColor: string
  accentColor: 'default' | 'blue' | 'green' | 'yellow' | 'pink' | 'orange' | 'purple' | 'red' | 'black' | 'custom'
}

export type PresetAccentColor = Exclude<AppSettings['accentColor'], 'custom' | 'default'>

export const SETTINGS_KEY = 'yanka.settings.v1'
export const SETTINGS_SCHEMA_VERSION = 3

export const DEFAULT_SETTINGS: AppSettings = {
  version: SETTINGS_SCHEMA_VERSION,
  theme: 'system',
  textSize: 'medium',
  animations: true,
  language: 'be',
  responseLanguage: 'be',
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

type Rgb = { r: number; g: number; b: number }

function hexToRgb(hex: string): Rgb {
  const value = hex.replace('#', '')
  const number = Number.parseInt(value, 16)
  return {
    r: (number >> 16) & 255,
    g: (number >> 8) & 255,
    b: number & 255,
  }
}

function rgbToHex({ r, g, b }: Rgb): string {
  return `#${[r, g, b]
    .map((channel) => Math.round(channel).toString(16).padStart(2, '0'))
    .join('')}`
}

function mixRgb(from: Rgb, to: Rgb, amount: number): Rgb {
  return {
    r: from.r + (to.r - from.r) * amount,
    g: from.g + (to.g - from.g) * amount,
    b: from.b + (to.b - from.b) * amount,
  }
}

function relativeLuminance({ r, g, b }: Rgb) {
  const channels = [r, g, b].map((channel) => {
    const value = channel / 255
    return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
}

function contrastRatio(first: Rgb, second: Rgb) {
  const firstLuminance = relativeLuminance(first)
  const secondLuminance = relativeLuminance(second)
  const lighter = Math.max(firstLuminance, secondLuminance)
  const darker = Math.min(firstLuminance, secondLuminance)
  return (lighter + 0.05) / (darker + 0.05)
}

const BLACK: Rgb = { r: 0, g: 0, b: 0 }
const WHITE: Rgb = { r: 255, g: 255, b: 255 }
const LIGHT_ACCENT_LINE_BACKGROUNDS: Rgb[] = [
  { r: 250, g: 250, b: 249 },
  { r: 254, g: 254, b: 254 },
  { r: 245, g: 245, b: 243 },
  { r: 238, g: 238, b: 235 },
  { r: 234, g: 234, b: 230 },
]
const DARK_ACCENT_LINE_BACKGROUNDS: Rgb[] = [
  { r: 23, g: 24, b: 25 },
  { r: 31, g: 32, b: 34 },
  { r: 28, g: 29, b: 31 },
  { r: 41, g: 42, b: 44 },
  { r: 43, g: 44, b: 46 },
]
const MIN_ACCENT_LINE_CONTRAST = 3.1
const MIN_AMBIENT_ACCENT_LUMINANCE = 0.06

export function getAccentContrast(hex: string): string {
  const luminance = relativeLuminance(hexToRgb(hex))
  const whiteContrast = 1.05 / (luminance + 0.05)
  const blackContrast = (luminance + 0.05) / 0.05
  return whiteContrast >= blackContrast ? '#ffffff' : '#17191d'
}

export function getAccentLine(hex: string, effectiveDark: boolean): string {
  const accent = hexToRgb(hex)
  const backgrounds = effectiveDark ? DARK_ACCENT_LINE_BACKGROUNDS : LIGHT_ACCENT_LINE_BACKGROUNDS
  const mixTarget = effectiveDark ? WHITE : BLACK
  const baseMix = effectiveDark ? 0.32 : 0.28
  const candidateAt = (amount: number) => rgbToHex(mixRgb(accent, mixTarget, amount))
  const passes = (candidate: string, background: Rgb) =>
    contrastRatio(hexToRgb(candidate), background) >= MIN_ACCENT_LINE_CONTRAST

  const minimumAmount = (background: Rgb) => {
    if (passes(candidateAt(baseMix), background)) return baseMix

    let low = baseMix
    let high = 1

    for (let index = 0; index < 32; index += 1) {
      const amount = (low + high) / 2
      if (passes(candidateAt(amount), background)) {
        high = amount
      } else {
        low = amount
      }
    }

    return high
  }

  const amount = Math.max(...backgrounds.map(minimumAmount))
  return candidateAt(amount)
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
    responseLanguage: settings.responseLanguage === 'ru' ? 'ru' : DEFAULT_SETTINGS.responseLanguage,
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
  document.documentElement.style.setProperty('--accent-line', getAccentLine(accent, effectiveDark))
  document.documentElement.style.setProperty('--accent-line-on-dark', getAccentLine(accent, true))
  document.documentElement.dataset.accentLuminance =
    relativeLuminance(hexToRgb(accent)) < MIN_AMBIENT_ACCENT_LUMINANCE ? 'low' : 'normal'
}
