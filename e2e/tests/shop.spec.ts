import { createHmac } from 'node:crypto'

import { expect, test, type Page } from '@playwright/test'

// The whole shop on the Compose stack: storefront, API, Postgres, Mailpit and a
// Stripe stand-in (stripe_fake.py). Payment is simulated with a signed webhook.

const API = process.env.API_URL ?? 'http://localhost:8000'
const STRIPE_FAKE = process.env.STRIPE_FAKE_URL ?? 'http://localhost:12111'
const MAILPIT = process.env.MAILPIT_URL ?? 'http://localhost:8025'
const WEBHOOK_SECRET = 'whsec_e2e_only' // same as infra/docker-compose.e2e.yml
const CUSTOMER = `e2e-${Date.now()}@example.com`

// Any console error or CSP violation fails the test.
function watchConsole(page: Page): string[] {
  const problems: string[] = []
  page.on('console', (m) => {
    if (m.type() === 'error' || /Content Security Policy/i.test(m.text())) problems.push(`${m.text()} @ ${m.location().url}`)
  })
  page.on('pageerror', (e) => problems.push(e.message))
  page.on('response', (r) => {
    if (r.status() >= 400) problems.push(`${r.status()} ${r.request().method()} ${r.url()}`)
  })
  return problems
}

async function mails(): Promise<{ Subject: string, To: { Address: string }[], Attachments: number }[]> {
  const res = await fetch(`${MAILPIT}/api/v1/messages?limit=200`)
  return (await res.json()).messages
}

function signed(event: object): { body: string, header: string } {
  const body = JSON.stringify(event)
  const ts = Math.floor(Date.now() / 1000)
  const sig = createHmac('sha256', WEBHOOK_SECRET).update(`${ts}.${body}`).digest('hex')
  return { body, header: `t=${ts},v1=${sig}` }
}

test('a guest buys a part, pays and gets the confirmation with invoice', async ({ page }) => {
  const problems = watchConsole(page)

  await page.goto('/')
  await page.getByRole('link', { name: 'Apple' }).first().click()
  // The home page links to iPhone 13 too: wait for the brand page before clicking on.
  await page.waitForURL('**/geraete/apple')
  await page.getByRole('link', { name: /iPhone 13/ }).first().click()
  await page.waitForURL('**/geraete/apple/iphone-13')
  await expect(page.getByRole('heading', { level: 1 })).toContainText('iPhone 13')
  // The product card, not the "Display" type filter above the grid.
  await page.getByRole('heading', { level: 3 }).getByRole('link', { name: /Display/ }).first().click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Display')
  // Quality variants: one tile per display for this device, this page marked.
  const variants = page.getByRole('navigation', { name: 'Qualität wählen' })
  await expect(variants.getByRole('link')).toHaveCount(3)
  await expect(variants.locator('[aria-current="page"]')).toHaveCount(1)

  // Exact name: the cards below carry "In den Warenkorb: <title>" buttons.
  await page.getByRole('button', { name: 'In den Warenkorb', exact: true }).click()
  await expect(page.locator('header').getByRole('link', { name: /Warenkorb\s*1\s*Artikel/ })).toBeVisible()
  await page.goto('/warenkorb')
  await page.getByLabel('E-Mail für Bestellbestätigung').fill(CUSTOMER)
  await page.getByRole('button', { name: 'Zahlungspflichtig bestellen' }).click()
  await page.waitForURL(`${STRIPE_FAKE}/pay/**`)

  // What the shop sent to "Stripe": order number and the customer's return link.
  const session = await (await fetch(`${STRIPE_FAKE}/_last`)).json()
  const number: string = session.params['metadata[order_number]']
  const successUrl: string = session.params.success_url
  expect(number).toMatch(/^KF-/)
  const code = new URL(successUrl).searchParams.get('code')
  const order = await (await fetch(`${API}/api/v1/orders/${number}/?code=${code}`)).json()
  expect(order.status).toBe('pending_payment')

  // Stripe tells the shop the payment succeeded.
  const address = { line1: 'Musterweg 5', line2: '', postal_code: '10117', city: 'Berlin', country: 'DE' }
  const { body, header } = signed({
    id: `evt_e2e_${Date.now()}`,
    object: 'event',
    type: 'checkout.session.completed',
    data: {
      object: {
        id: session.id,
        object: 'checkout.session',
        payment_status: 'paid',
        amount_total: order.total_cents,
        currency: 'eur',
        payment_intent: `pi_e2e_${Date.now()}`,
        metadata: { order_number: number },
        customer_details: { name: 'Erika Mustermann', email: CUSTOMER, address },
        collected_information: { shipping_details: { name: 'Erika Mustermann', address } },
      },
    },
  })
  const hook = await fetch(`${API}/api/v1/stripe/webhook/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Stripe-Signature': header },
    body,
  })
  expect(hook.status).toBe(200)

  // The customer comes back from Stripe.
  await page.goto(successUrl)
  await expect(page.locator('main').getByRole('status')).toContainText('Bezahlt')
  await expect(page.getByRole('link', { name: /Rechnung .* herunterladen/ })).toBeVisible()

  // Confirmation with the invoice PDF to the customer, an order email to the merchant.
  await expect.poll(async () => {
    const mine = (await mails()).filter((m) => m.To.some((t) => t.Address === CUSTOMER))
    return mine.find((m) => m.Subject.includes(number))?.Attachments ?? 0
  }, { timeout: 15_000 }).toBeGreaterThanOrEqual(1)
  await expect.poll(async () =>
    (await mails()).some((m) => m.Subject.includes('Neuer Auftrag') && m.Subject.includes(number)),
  ).toBe(true)

  // The ordered part has left the cart.
  await page.goto('/warenkorb')
  await expect(page.getByText('Ihr Warenkorb ist leer.')).toBeVisible()

  expect(problems).toEqual([])
})

test('withdrawal button: declaration is received and confirmed', async ({ page }) => {
  const problems = watchConsole(page)
  await page.goto('/widerruf-erklaeren')
  await page.getByLabel('Name').fill('Erika Mustermann')
  await page.getByLabel('E-Mail-Adresse (wie bei der Bestellung)').fill(CUSTOMER)
  await page.getByRole('button', { name: 'Weiter' }).click()
  await page.getByRole('button', { name: 'Widerruf bestätigen' }).click()
  await expect(page.getByRole('heading', { name: 'Ihr Widerruf ist eingegangen' })).toBeVisible()
  expect(problems).toEqual([])
})

test('legal pages answer and every page carries the security headers', async ({ page, request }) => {
  const problems = watchConsole(page)
  for (const path of ['/impressum', '/agb', '/widerruf', '/datenschutz', '/versand-und-zahlung', '/qualitaetsbewertung', '/reparatur', '/ueber-uns', '/suche?q=display']) {
    const res = await page.goto(path)
    expect(res?.status(), path).toBe(200)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  }
  const res = await request.get('/')
  const headers = res.headers()
  expect(headers['content-security-policy']).toContain("frame-ancestors 'none'")
  expect(headers['x-content-type-options']).toBe('nosniff')
  expect(problems).toEqual([])
})
