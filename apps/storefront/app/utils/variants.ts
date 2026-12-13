import type { Spec } from '../../shared/types/api'

export type { Spec }

/** Rows of the quality comparison: one per spec label, one value (or null) per variant. */
export function compareRows(variants: { specs: Spec[] }[]): { label: string, values: (string | null)[] }[] {
  const labels: string[] = []
  for (const variant of variants) {
    for (const spec of variant.specs) {
      if (!labels.includes(spec.label)) labels.push(spec.label)
    }
  }
  return labels.map((label) => ({
    label,
    values: variants.map((variant) => variant.specs.find((s) => s.label === label)?.value ?? null),
  }))
}
