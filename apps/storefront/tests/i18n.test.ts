import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

// vue-i18n treats "|" as a plural separator. Only these keys are meant as plurals;
// a literal pipe elsewhere must be written as {'|'}.
const PLURAL_KEYS = new Set(['home.models', 'brand.parts', 'device.count'])

function flatten(obj: Record<string, unknown>, prefix = ''): [string, string][] {
  return Object.entries(obj).flatMap(([k, v]) =>
    typeof v === 'string' ? [[prefix + k, v] as [string, string]] : flatten(v as Record<string, unknown>, `${prefix}${k}.`),
  )
}

const messages = flatten(JSON.parse(readFileSync(new URL('../i18n/locales/de.json', import.meta.url), 'utf8')))

test('no accidental plural separators in German texts', () => {
  const offending = messages
    .filter(([key, text]) => !PLURAL_KEYS.has(key) && text.replace(/\{'\|'\}/g, '').includes('|'))
    .map(([key]) => key)
  assert.deepEqual(offending, [])
})

test('the quality score label never uses forbidden claim words', () => {
  const forbidden = /geprüft|getestet|zertifiziert|unabhängig|testsieger|siegel|tüv/i
  const hits = messages.filter(([, text]) => forbidden.test(text)).map(([key]) => key)
  assert.deepEqual(hits, [])
})

test('every legal page has its own meta description', async () => {
  const { readdirSync } = await import('node:fs')
  const pagesDir = new URL('../app/pages/', import.meta.url)
  const slugs = readdirSync(pagesDir)
    .filter((f) => f.endsWith('.vue'))
    .map((f) => readFileSync(new URL(f, pagesDir), 'utf8').match(/<LegalPage slug="([^"]+)"/)?.[1])
    .filter(Boolean) as string[]
  assert.ok(slugs.length >= 6)
  const descriptions = new Map(messages)
  for (const slug of slugs) {
    const text = descriptions.get(`legal.descriptions.${slug}`) ?? ''
    assert.ok(text.length >= 50 && text.length <= 160, `legal.descriptions.${slug}: ${text.length} chars`)
  }
})
