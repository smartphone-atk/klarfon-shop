import assert from 'node:assert/strict'
import { test } from 'node:test'

import { compareRows } from '../app/utils/variants.ts'

const v = (slug: string, specs: [string, string][]) => ({ slug, specs: specs.map(([label, value]) => ({ label, value })) })

test('rows line up specs with the same label, in the order they first appear', () => {
  const rows = compareRows([
    v('a', [['Panel', 'OLED'], ['Auflösung', '2532 × 1170']]),
    v('b', [['Panel', 'Soft-OLED'], ['Stromverbrauch', 'Niedrig']]),
  ])
  assert.deepEqual(rows, [
    { label: 'Panel', values: ['OLED', 'Soft-OLED'] },
    { label: 'Auflösung', values: ['2532 × 1170', null] },
    { label: 'Stromverbrauch', values: [null, 'Niedrig'] },
  ])
})

test('no rows when no variant has technical data', () => {
  assert.deepEqual(compareRows([v('a', []), v('b', [])]), [])
})
