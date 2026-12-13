/**
 * Reads back the labelled lines our export writes into a Wix product description
 * (apps/api/catalog/wix_export.py, ADR 0030). The labels must stay the same on both
 * sides. Lines it does not recognise stay the description, so a product written or
 * edited by hand in Wix still shows, just with fewer details.
 */
export type Condition = 'original' | 'refurbished' | 'aftermarket'

export interface ParsedDescription {
  description: string
  specs: { label: string, value: string }[]
  condition: Condition | null
  warrantyMonths: number | null
  qualityGrade: number | null
  manufacturerName: string
  manufacturerAddress: string
  euContact: string
  safetyInfo: string
}

// Offer.Condition labels in the Django model.
const CONDITIONS: Record<string, Condition> = {
  Original: 'original',
  Refurbished: 'refurbished',
  Nachbau: 'aftermarket',
}

const FITS = 'Passend für:'
const SPECS = 'Technische Daten:'
const CONDITION = 'Zustand:'
const WARRANTY = /^Gewährleistung:\s*(\d{1,3})\s*Monate$/
const QUALITY = /^Klarfon-Qualitätsbewertung \(eigene Einschätzung\):\s*([1-5])\s*von\s*5$/
const MAKER = 'Hersteller:'
const EU_CONTACT = 'Verantwortliche Person in der EU:'
const SAFETY = 'Sicherheitshinweise:'
const LABELLED = [FITS, SPECS, CONDITION, MAKER, EU_CONTACT, SAFETY]

const ENTITIES: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'", nbsp: ' ' }

function toLines(text: string): string[] {
  let plain = text
  if (/<[a-z][^>]*>/i.test(text)) {
    plain = text
      .replace(/<br\s*\/?>/gi, '\n')
      .replace(/<\/(p|div|li|h[1-6])>/gi, '\n')
      .replace(/<[^>]+>/g, '')
      .replace(/&(amp|lt|gt|quot|#39|nbsp);/g, (_, name: string) => ENTITIES[name] ?? '')
  }
  return plain.split(/\r?\n/).map((line) => line.trim())
}

function isField(line: string): boolean {
  return LABELLED.some((label) => line.startsWith(label)) || WARRANTY.test(line) || QUALITY.test(line)
}

function after(line: string, label: string): string {
  return line.slice(label.length).trim()
}

export function parseDescription(text: string | null | undefined): ParsedDescription {
  const parsed: ParsedDescription = {
    description: '',
    specs: [],
    condition: null,
    warrantyMonths: null,
    qualityGrade: null,
    manufacturerName: '',
    manufacturerAddress: '',
    euContact: '',
    safetyInfo: '',
  }
  const rest: string[] = []
  let inSpecs = false
  for (const line of toLines(text ?? '')) {
    if (inSpecs) {
      const colon = line.indexOf(':')
      if (line && !isField(line) && colon > 0) {
        parsed.specs.push({ label: line.slice(0, colon).trim(), value: line.slice(colon + 1).trim() })
        continue
      }
      inSpecs = false
    }
    const warranty = WARRANTY.exec(line)
    const quality = QUALITY.exec(line)
    if (line === SPECS) inSpecs = true
    else if (line.startsWith(FITS)) continue // devices come from the categories
    else if (line.startsWith(CONDITION)) parsed.condition = CONDITIONS[after(line, CONDITION)] ?? null
    else if (warranty) parsed.warrantyMonths = Number(warranty[1])
    else if (quality) parsed.qualityGrade = Number(quality[1])
    else if (line.startsWith(MAKER)) {
      const value = after(line, MAKER)
      const comma = value.indexOf(',')
      parsed.manufacturerName = comma < 0 ? value : value.slice(0, comma).trim()
      parsed.manufacturerAddress = comma < 0 ? '' : value.slice(comma + 1).trim()
    } else if (line.startsWith(EU_CONTACT)) parsed.euContact = after(line, EU_CONTACT)
    else if (line.startsWith(SAFETY)) parsed.safetyInfo = after(line, SAFETY)
    else rest.push(line)
  }
  parsed.description = cleanWording(rest.join('\n').replace(/\n{3,}/g, '\n\n').trim())
  return parsed
}

// Klarfon's wording rules (CLAUDE.md, ADR 0031) for text written in the shop's Wix:
// no place names of the physical shop and no claims we do not make. A sentence that
// breaks them is left out whole; "aus Berlin" alone is cut from an otherwise fine one.
const FORBIDDEN = /berlin|neukölln|sonnenallee|geprüft|zertifiziert|testsieger|unabhängig/i
export function cleanWording(text: string): string {
  return text
    .split('\n')
    .map((line) => line
      .replace(/\s+aus Berlin(?=\s)/gi, '')
      .split(/(?<=[.!?])\s+/)
      .filter((s) => !FORBIDDEN.test(s))
      .join(' ')
      .trim())
    .filter((line, i, all) => line || (i > 0 && all[i - 1]))
    .join('\n')
    .trim()
}

