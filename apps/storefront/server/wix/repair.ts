/**
 * Repair requests from /reparatur go to the Wix form "Reparaturanfrage" on the sp-atk.de
 * site (ADR 0034). Wix stores them under Forms & Submissions and emails the owner.
 * Everything is checked here before it reaches Wix.
 */
export const REPAIR_FORM_ID = '3f4da27c-7f56-4718-a7df-356b55f90b0f'

// Ways to get the device to us; the page offers exactly these.
export const SHIPPING_OPTIONS = ['Per Post einsenden', 'Im Laden abgeben'] as const

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
// eslint-disable-next-line no-control-regex
const CONTROL = /[\u0000-\u0008\u000b-\u001f\u007f]+/g

function clean(value: unknown, max: number): string {
  return typeof value === 'string' ? value.replace(CONTROL, ' ').trim().slice(0, max) : ''
}

export type RepairResult =
  | { ok: true, values: Record<string, string> }
  | { ok: false, detail: string }

/** Checks a request from the page and returns the Wix form values (field keys of the form). */
export function repairSubmission(raw: unknown, number: string): RepairResult {
  const b = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>
  const repairs = (Array.isArray(b.reparatur) ? b.reparatur : [])
    .map((r) => clean(r, 60)).filter(Boolean).slice(0, 12)
  const d = {
    marke: clean(b.marke, 60),
    modell: clean(b.modell, 100),
    reparatur: repairs.join(', ').slice(0, 400),
    beschreibung: clean(b.beschreibung, 2000),
    produkt: clean(b.produkt, 200),
    imei: clean(b.imei, 40).replace(/[^A-Za-z0-9]/g, '').slice(0, 20),
    sperre: clean(b.sperre, 40),
    sperrcode: clean(b.sperrcode, 64),
    versand: clean(b.versand, 40),
    name: clean(b.name, 80),
    telefon: clean(b.telefon, 40),
    email: clean(b.email, 120),
  }
  if (!d.marke || !d.modell || !d.reparatur || !d.sperre || !d.name || !d.telefon) {
    return { ok: false, detail: 'Bitte alle Pflichtfelder ausfüllen.' }
  }
  if (!EMAIL.test(d.email)) return { ok: false, detail: 'Bitte eine gültige E-Mail-Adresse angeben.' }
  if (!(SHIPPING_OPTIONS as readonly string[]).includes(d.versand)) {
    return { ok: false, detail: 'Bitte wählen Sie, wie das Gerät zu uns kommt.' }
  }
  if (b.haftung !== true || b.datenschutz !== true) {
    return { ok: false, detail: 'Bitte bestätigen Sie den Haftungsausschluss und die Datenschutzerklärung.' }
  }
  const values: Record<string, string> = {
    anfrage_nr_f22a: number,
    marke_88f4: d.marke,
    modell_3647: d.modell,
    reparatur_8767: d.reparatur,
  }
  if (d.beschreibung) values.beschreibung_023c = d.beschreibung
  if (d.produkt) values.einbau_produkt_0c1e = d.produkt
  values.name_5c68 = d.name
  values.telefon_e1bd = d.telefon
  values.email_68e8 = d.email
  if (d.imei) values.imei_8ab0 = d.imei
  values.sperre_bba1 = d.sperre
  if (d.sperrcode) values.sperrcode_da66 = d.sperrcode
  values.haftung_2758 = 'Haftungsausschluss akzeptiert ✓'
  values.abgabe_2389 = d.versand
  return { ok: true, values }
}

/** Short request number for the customer, e.g. "R4K9ZQ". */
export function repairNumber(now = Date.now()): string {
  const random = Math.floor(Math.random() * 36 ** 2).toString(36)
  return `R${(now.toString(36) + random).toUpperCase().slice(-6).padStart(6, '0')}`
}
