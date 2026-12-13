import assert from 'node:assert/strict'
import { test } from 'node:test'

import { REPAIR_FORM_ID, repairSubmission } from '../server/wix/repair.ts'
import { handleWix, type WixApi } from '../server/wix/handler.ts'

const valid = {
  marke: 'Apple', modell: 'iPhone 13 Pro', reparatur: ['Display', 'Akku'], beschreibung: 'Glas gebrochen',
  imei: '35-123456-789012-3', sperre: 'PIN – 6-stellig', sperrcode: '123456', haftung: true,
  versand: 'Per Post einsenden', name: 'Max Muster', telefon: '0151 1234567', email: 'max@example.com',
  datenschutz: true,
}

test('a complete request becomes the Wix form values', () => {
  const res = repairSubmission(valid, 'R1A2B3')
  assert.ok(res.ok)
  assert.deepEqual(res.values, {
    anfrage_nr_f22a: 'R1A2B3', marke_88f4: 'Apple', modell_3647: 'iPhone 13 Pro', reparatur_8767: 'Display, Akku',
    beschreibung_023c: 'Glas gebrochen', name_5c68: 'Max Muster', telefon_e1bd: '0151 1234567',
    email_68e8: 'max@example.com', imei_8ab0: '351234567890123', sperre_bba1: 'PIN – 6-stellig',
    sperrcode_da66: '123456', haftung_2758: 'Haftungsausschluss akzeptiert ✓', abgabe_2389: 'Per Post einsenden',
  })
})

test('required fields and consents are checked', () => {
  for (const key of ['marke', 'modell', 'reparatur', 'sperre', 'versand', 'name', 'telefon', 'email'] as const) {
    const res = repairSubmission({ ...valid, [key]: key === 'reparatur' ? [] : '' }, 'R1')
    assert.equal(res.ok, false, key)
  }
  assert.equal(repairSubmission({ ...valid, haftung: false }, 'R1').ok, false)
  assert.equal(repairSubmission({ ...valid, datenschutz: false }, 'R1').ok, false)
  assert.equal(repairSubmission({ ...valid, email: 'kein-at' }, 'R1').ok, false)
  assert.equal(repairSubmission({ ...valid, versand: 'Abholung per Drohne' }, 'R1').ok, false)
  assert.equal(repairSubmission(null, 'R1').ok, false)
})

test('text is cut to size and control characters are removed', () => {
  const res = repairSubmission({ ...valid, beschreibung: 'a\u0000b'.padEnd(5000, 'x'), sperrcode: '' }, 'R1')
  assert.ok(res.ok)
  assert.equal(res.values.beschreibung_023c!.length, 2000)
  assert.ok(!res.values.beschreibung_023c!.includes('\u0000'))
  assert.equal('sperrcode_da66' in res.values, false)
})

test('the repair route sends one submission to the Reparaturanfrage form', async () => {
  const sent: { formId: string, values: Record<string, string> }[] = []
  const api = { submitForm: async (formId: string, values: Record<string, string>) => { sent.push({ formId, values }) } }
  const res = await handleWix({ method: 'POST', path: '/api/v1/reparatur/', query: {}, body: valid }, api as unknown as WixApi)
  assert.equal(res!.status, 200)
  const id = (res!.body as { id: string }).id
  assert.match(id, /^R[0-9A-Z]{6}$/)
  assert.equal(sent.length, 1)
  assert.equal(sent[0]!.formId, REPAIR_FORM_ID)
  assert.equal(sent[0]!.values.anfrage_nr_f22a, id)
  const bad = await handleWix({ method: 'POST', path: '/api/v1/reparatur/', query: {}, body: { ...valid, name: '' } }, api as unknown as WixApi)
  assert.equal(bad!.status, 400)
  assert.equal(sent.length, 1)
  // A filled honeypot is accepted silently and sent nowhere.
  const bot = await handleWix({ method: 'POST', path: '/api/v1/reparatur/', query: {}, body: { ...valid, website: 'x' } }, api as unknown as WixApi)
  assert.equal(bot!.status, 200)
  assert.equal(sent.length, 1)
})
