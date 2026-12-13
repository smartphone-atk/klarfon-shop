import assert from 'node:assert/strict'
import { test } from 'node:test'

import { canonicalPath, listingSeo, normalizePath, preconnectLinks } from '../app/utils/seo.ts'

test('normalizePath drops trailing slashes and the query, keeps the root', () => {
  assert.equal(normalizePath('/geraete/apple/'), '/geraete/apple')
  assert.equal(normalizePath('/teile/x?ref=1'), '/teile/x')
  assert.equal(normalizePath('/'), '/')
  assert.equal(normalizePath(''), '/')
})

test('canonicalPath builds an absolute URL without a trailing slash', () => {
  assert.equal(canonicalPath('https://klarfon.example/', '/teile/a/'), 'https://klarfon.example/teile/a')
  assert.equal(canonicalPath('https://klarfon.example', '/'), 'https://klarfon.example/')
})

test('an unfiltered listing is indexable with a clean canonical', () => {
  const seo = listingSeo('https://k.example', '/geraete/apple/iphone-13', {})
  assert.equal(seo.robots, 'index, follow')
  assert.equal(seo.canonical, 'https://k.example/geraete/apple/iphone-13')
})

test('a filtered listing is noindex and points its canonical to the unfiltered page', () => {
  const seo = listingSeo('https://k.example', '/geraete/apple/iphone-13', { typ: 'display' })
  assert.equal(seo.robots, 'noindex, follow')
  assert.equal(seo.canonical, 'https://k.example/geraete/apple/iphone-13')
})

test('page 2 and later stay indexable with a self canonical', () => {
  const seo = listingSeo('https://k.example', '/geraete/apple/iphone-13', { seite: '2' })
  assert.equal(seo.robots, 'index, follow')
  assert.equal(seo.canonical, 'https://k.example/geraete/apple/iphone-13?seite=2')
})

test('page 1 given explicitly canonicalises to the bare path', () => {
  const seo = listingSeo('https://k.example', '/geraete/apple', { seite: '1' })
  assert.equal(seo.canonical, 'https://k.example/geraete/apple')
})

test('unknown query parameters do not create indexable variants', () => {
  const seo = listingSeo('https://k.example', '/geraete/apple', { utm_source: 'x' })
  assert.equal(seo.robots, 'index, follow')
  assert.equal(seo.canonical, 'https://k.example/geraete/apple')
})

test('a nonsense page number falls back to page 1', () => {
  const seo = listingSeo('https://k.example', '/geraete/apple', { seite: 'abc' })
  assert.equal(seo.canonical, 'https://k.example/geraete/apple')
})

test('preconnectLinks opens one early connection per foreign image origin', () => {
  const links = preconnectLinks(
    ['https://api.klarfon.de/media/a.png', 'https://api.klarfon.de/media/b.png', '/media/c.png', 'not a url'],
    'https://klarfon.de',
  )
  assert.deepEqual(links, [{ rel: 'preconnect', href: 'https://api.klarfon.de' }])
  assert.deepEqual(preconnectLinks(['https://klarfon.de/x.png'], 'https://klarfon.de/'), [])
})
