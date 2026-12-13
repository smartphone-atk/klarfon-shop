/**
 * Wix sends amounts as decimal strings ("119.9"). Our pages work in integer cents
 * (our money rule), so the string is read digit by digit and never
 * through a float, where 0.29 * 100 is 28.999….
 */
const AMOUNT = /^(\d{1,9})(?:\.(\d{1,2}))?$/

export function amountToCents(amount: string | null | undefined): number {
  const match = typeof amount === 'string' ? AMOUNT.exec(amount.trim()) : null
  if (!match) throw new Error(`Not a plain amount: ${JSON.stringify(amount)}`)
  return Number(match[1]) * 100 + Number((match[2] ?? '').padEnd(2, '0'))
}
