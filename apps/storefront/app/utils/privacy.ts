// Error reports must not carry personal data or guest access codes (ADR 0014).
// The order page URL holds the access code in its query, so every URL loses its
// query and fragment; cookies, cookie and referrer headers are dropped. Pure
// functions: used by sentry.client.config.ts and sentry.server.config.ts.

import type { DataCollection } from '@sentry/core'

type Dict = Record<string, unknown>

// Sentry SDK data collection: nothing about the visitor or the request beyond the
// path and the error itself (the SDK's defaults collect all of these).
export const SENTRY_DATA_COLLECTION: DataCollection = {
  userInfo: false,
  cookies: false,
  httpHeaders: false,
  httpBodies: [],
  urlQueryParams: false,
  databaseQueryData: false,
  queues: false,
  stackFrameVariables: false,
}
type ScrubbableEvent = {
  request?: { url?: string, headers?: { [key: string]: string }, query_string?: unknown, cookies?: unknown, data?: unknown }
  transaction?: string
  contexts?: { [name: string]: { [key: string]: unknown } | undefined }
}

export function stripQuery<T extends string | undefined>(url: T): T {
  if (typeof url !== 'string') return url
  return url.split(/[?#]/, 1)[0] as T
}

const DROP_HEADERS = new Set(['cookie', 'referer', 'authorization', 'x-forwarded-for', 'x-klarfon-client-ip'])

export function scrubEvent<E extends ScrubbableEvent>(event: E): E {
  if (event.request) {
    const { query_string: _q, cookies: _c, data: _d, ...rest } = event.request
    const headers = rest.headers
      ? Object.fromEntries(Object.entries(rest.headers).filter(([k]) => !DROP_HEADERS.has(k.toLowerCase())))
      : undefined
    event.request = { ...rest, url: stripQuery(rest.url), ...(headers ? { headers } : {}) } as E['request']
  }
  if (event.transaction) event.transaction = stripQuery(event.transaction)
  // e.g. contexts.nuxt.path from Sentry's Nitro error handler
  for (const ctx of Object.values(event.contexts || {})) {
    if (!ctx) continue
    for (const key of ['path', 'url']) {
      if (typeof ctx[key] === 'string') ctx[key] = stripQuery(ctx[key] as string)
    }
  }
  return event
}

export function scrubBreadcrumb<B extends { data?: Dict }>(crumb: B): B {
  if (crumb.data) {
    for (const key of ['url', 'from', 'to']) {
      if (typeof crumb.data[key] === 'string') crumb.data[key] = stripQuery(crumb.data[key] as string)
    }
  }
  return crumb
}
