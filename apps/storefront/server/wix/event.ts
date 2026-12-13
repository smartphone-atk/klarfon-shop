/**
 * Runs the Wix handler for one request (ADR 0030): reads the browser's visitor tokens
 * from the httpOnly cookie, writes renewed ones back, and maps Wix failures to 503 so
 * the pages show "temporarily unavailable", never "not found".
 */
import type { Tokens } from '@wix/sdk'
import { getCookie, getQuery, type H3Event, readBody, setCookie, setResponseStatus } from 'h3'

import { wixApi } from './api.ts'
import { handleWix } from './handler.ts'

export const TOKEN_COOKIE = 'kf_wix'
const TOKEN_MAX_AGE = 60 * 60 * 24 * 30

function readTokens(event: H3Event): Tokens | undefined {
  const raw = getCookie(event, TOKEN_COOKIE)
  if (!raw) return undefined
  try {
    return JSON.parse(raw) as Tokens
  } catch {
    return undefined
  }
}

/** The response body, or undefined when the path is not Wix's (forward it). */
export async function handleWixEvent(
  event: H3Event,
  config: { wixClientId: string, siteUrl: string },
): Promise<unknown | undefined> {
  const method = event.method
  const body = method === 'POST' || method === 'PATCH' ? await readBody(event).catch(() => undefined) : undefined
  const api = wixApi({
    clientId: config.wixClientId,
    siteUrl: config.siteUrl,
    tokens: readTokens(event),
    saveTokens: (tokens) => setCookie(event, TOKEN_COOKIE, JSON.stringify(tokens), {
      httpOnly: true,
      secure: config.siteUrl.startsWith('https://'),
      sameSite: 'lax',
      path: '/',
      maxAge: TOKEN_MAX_AGE,
    }),
  })
  try {
    const res = await handleWix({ method, path: event.path, query: getQuery(event), body }, api)
    if (!res) return undefined
    setResponseStatus(event, res.status)
    return res.body
  } catch (error) {
    console.error('Wix request failed', event.path, error)
    setResponseStatus(event, 503)
    return { detail: 'Der Shop ist gerade nicht erreichbar. Bitte später erneut versuchen.' }
  }
}
