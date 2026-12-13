import assert from 'node:assert/strict'
import { test } from 'node:test'

import { isCancelled, isMissing, leftPageError, pageErrorStatus, retryIfCancelled } from '../app/utils/errors.ts'

test('only an API answer of 404 means the page does not exist', () => {
  assert.equal(pageErrorStatus({ statusCode: 404 }), 404)
})

test('everything else is a temporary failure, never a 404', () => {
  for (const error of [
    { statusCode: 500 },
    { statusCode: 502 },
    { statusCode: 429 },
    {}, // aborted or network error: no status at all
    null,
    undefined,
  ]) {
    assert.equal(pageErrorStatus(error), 503, JSON.stringify(error))
  }
})

test('a missing record without an error is a 404', () => {
  assert.equal(pageErrorStatus(null, { missing: true }), 404)
})

// Nuxt 4 leaves a cancelled request "idle", with neither data nor error (asyncData.js).
test('a cancelled request is fetched once more, a finished one is not', async () => {
  let calls = 0
  const refresh = async () => { calls++ }
  await retryIfCancelled({ status: { value: 'idle' }, refresh })
  assert.equal(calls, 1)
  for (const status of ['success', 'error', 'pending']) {
    await retryIfCancelled({ status: { value: status }, refresh })
  }
  assert.equal(calls, 1)
})

test('empty data counts as missing only when the request finished', () => {
  assert.equal(pageErrorStatus(null, { missing: isMissing({ value: 'success' }) }), 404)
  assert.equal(pageErrorStatus(null, { missing: isMissing({ value: 'idle' }) }), 503)
})

test('a request still cancelled after the retry means the page is being left', () => {
  assert.equal(isCancelled({ value: 'idle' }), true)
  for (const status of ['success', 'error', 'pending']) assert.equal(isCancelled({ value: status }), false)
  // Leaving a page must not put a full-page error over the next one.
  assert.deepEqual(leftPageError(), { statusCode: 503, fatal: false })
})
