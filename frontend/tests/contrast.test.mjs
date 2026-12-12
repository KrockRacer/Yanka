import assert from 'node:assert/strict'
import test from 'node:test'
import { ACCENT_COLORS, getAccentContrast } from '../src/lib/settings.ts'

function luminance(hex) {
  const [red, green, blue] = hex.slice(1).match(/../g).map(pair => {
    const value = Number.parseInt(pair, 16) / 255
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4
  })
  return red * 0.2126 + green * 0.7152 + blue * 0.0722
}

test('accent text meets 4.5 on every preset and at the custom color threshold', () => {
  const grays = Array.from({ length: 256 }, (_, i) => '#' + i.toString(16).padStart(2, '0').repeat(3))
  for (const color of [...Object.values(ACCENT_COLORS), ...grays]) {
    const background = luminance(color)
    const foreground = luminance(getAccentContrast(color))
    const ratio = (Math.max(background, foreground) + 0.05) / (Math.min(background, foreground) + 0.05)
    assert.ok(ratio >= 4.5, color + ' contrast ' + ratio)
  }
})
