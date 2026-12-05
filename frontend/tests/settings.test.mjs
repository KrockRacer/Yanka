import assert from 'node:assert/strict'
import test from 'node:test'
import { DEFAULT_SETTINGS, normalizeSettings } from '../src/lib/settings.ts'

test('response language defaults to Belarusian independently of the interface', () => {
  assert.equal(DEFAULT_SETTINGS.responseLanguage, 'be')
  const legacy = normalizeSettings({ version: 2, language: 'ru' })
  assert.equal(legacy.language, 'ru')
  assert.equal(legacy.responseLanguage, 'be')
  assert.equal(normalizeSettings({ language: 'en', responseLanguage: 'ru' }).responseLanguage, 'ru')
  assert.equal(normalizeSettings({ responseLanguage: 'en' }).responseLanguage, 'be')
})
