import assert from 'node:assert/strict'
import { test } from 'node:test'

import { SENTRY_DATA_COLLECTION, scrubBreadcrumb, scrubEvent, stripQuery } from '../app/utils/privacy.ts'

test('stripQuery drops query and fragment, keeps the path', () => {
  assert.equal(stripQuery('https://klarfon.de/bestellung/K-1?code=geheim#x'), 'https://klarfon.de/bestellung/K-1')
  assert.equal(stripQuery('/api/v1/orders/K-1/?code=geheim'), '/api/v1/orders/K-1/')
  assert.equal(stripQuery('/teile/a'), '/teile/a')
  assert.equal(stripQuery(undefined), undefined)
})

test('error reports never carry access codes, cookies or query strings', () => {
  const event = scrubEvent({
    request: {
      url: 'https://klarfon.de/bestellung/K-1?code=geheim',
      query_string: 'code=geheim',
      cookies: { klarfon_cart: 'x' },
      headers: { Cookie: 'klarfon_cart=x', Referer: 'https://klarfon.de/bestellung/K-1?code=geheim', 'User-Agent': 'UA' },
    },
    transaction: '/bestellung/K-1?code=geheim',
  })
  assert.equal(event.request?.url, 'https://klarfon.de/bestellung/K-1')
  assert.equal(event.request?.query_string, undefined)
  assert.equal(event.request?.cookies, undefined)
  assert.deepEqual(event.request?.headers, { 'User-Agent': 'UA' })
  assert.equal(event.transaction, '/bestellung/K-1')
})

test('breadcrumbs lose query strings in urls and navigation targets', () => {
  const fetchCrumb = scrubBreadcrumb({ category: 'fetch', data: { url: '/api/v1/orders/K-1/?code=geheim', method: 'GET' } })
  assert.equal(fetchCrumb.data?.url, '/api/v1/orders/K-1/')
  const nav = scrubBreadcrumb({ category: 'navigation', data: { from: '/warenkorb', to: '/bestellung/K-1?code=geheim' } })
  assert.equal(nav.data?.to, '/bestellung/K-1')
})

test('the SDK collects no visitor data', () => {
  for (const key of ['userInfo', 'cookies', 'httpHeaders', 'urlQueryParams', 'stackFrameVariables'] as const) {
    assert.equal(SENTRY_DATA_COLLECTION[key], false, key)
  }
  assert.deepEqual(SENTRY_DATA_COLLECTION.httpBodies, [])
})

test('context paths added by the Nitro error handler lose their query too', () => {
  const event = scrubEvent({
    contexts: { nuxt: { method: 'GET', path: '/api/v1/orders/K-1/?code=geheim', tags: ['request'] }, runtime: { name: 'node' } },
  })
  assert.equal(event.contexts?.nuxt?.path, '/api/v1/orders/K-1/')
  assert.deepEqual(event.contexts?.runtime, { name: 'node' })
})
