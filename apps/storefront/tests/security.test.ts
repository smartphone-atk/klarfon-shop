import assert from 'node:assert/strict'
import { test } from 'node:test'

import { canonicalRedirect, clientIp, securityHeaders, sentryOrigin } from '../server/utils/security.ts'

test('clientIp uses the socket address unless the proxy header is trusted', () => {
  assert.equal(clientIp('6.6.6.6', '10.0.0.1', false), '10.0.0.1')
  assert.equal(clientIp(undefined, '10.0.0.1', true), '10.0.0.1')
})

test('clientIp takes the entry Render appended, never the one the client sent', () => {
  assert.equal(clientIp('6.6.6.6, 5.5.5.5', '10.0.0.1', true), '5.5.5.5')
  assert.equal(clientIp(' 5.5.5.5 ', '10.0.0.1', true), '5.5.5.5')
})

test('other shop domains redirect permanently to the canonical one, keeping the path', () => {
  const hosts = 'www.klarfon.de, klarfon.com,www.klarfon.com'
  const site = 'https://klarfon.de/'
  assert.equal(canonicalRedirect('klarfon.com', '/teile/a?x=1', site, hosts), 'https://klarfon.de/teile/a?x=1')
  assert.equal(canonicalRedirect('WWW.Klarfon.de', '/', site, hosts), 'https://klarfon.de/')
  assert.equal(canonicalRedirect('klarfon.de', '/', site, hosts), null)
  assert.equal(canonicalRedirect('klarfon-shop.onrender.com', '/', site, hosts), null)
  assert.equal(canonicalRedirect('klarfon.com', '/healthz', site, hosts), null)
  assert.equal(canonicalRedirect('klarfon.com', '/', site, ''), null)
})

test('security headers forbid framing and foreign scripts', () => {
  const h = securityHeaders(0)
  const csp = h['Content-Security-Policy']
  assert.match(csp, /default-src 'self'/)
  assert.match(csp, /script-src 'self' 'unsafe-inline';/)
  assert.match(csp, /frame-ancestors 'none'/)
  assert.match(csp, /object-src 'none'/)
  assert.equal(h['X-Frame-Options'], 'DENY')
  assert.equal(h['X-Content-Type-Options'], 'nosniff')
  assert.equal(h['Strict-Transport-Security'], undefined)
  assert.equal(securityHeaders(3600)['Strict-Transport-Security'], 'max-age=3600')
})

test('an extra image origin can be allowed (local Docker serves images over http)', () => {
  const csp = securityHeaders(0, 'http://localhost:8000')['Content-Security-Policy']
  assert.match(csp, /img-src 'self' data: https: http:\/\/localhost:8000;/)
})

test('sentryOrigin keeps only the ingest origin of a DSN, never the key', () => {
  assert.equal(sentryOrigin('https://abc123@o42.ingest.de.sentry.io/4507'), 'https://o42.ingest.de.sentry.io')
  assert.equal(sentryOrigin(''), '')
  assert.equal(sentryOrigin('not a url'), '')
  assert.equal(sentryOrigin('javascript:alert(1)'), '')
})

test('browser error reports may go to the Sentry ingest origin only', () => {
  const csp = securityHeaders(0, '', 'https://o42.ingest.de.sentry.io')['Content-Security-Policy']
  assert.match(csp, /connect-src 'self' https:\/\/o42\.ingest\.de\.sentry\.io;/)
  assert.match(securityHeaders(0)['Content-Security-Policy'], /connect-src 'self';/)
})
