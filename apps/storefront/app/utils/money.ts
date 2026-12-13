const eur = new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' })

/** Format integer cents for display only. Never calculate with the result. */
export function formatCents(cents: number): string {
  return eur.format(cents / 100)
}
