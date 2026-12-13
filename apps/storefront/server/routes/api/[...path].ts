// Forwards /api/** to Django (or answers from Wix, see below). The browser and the SSR renderer both use this
// route, so there is no CORS and Django stays the only data source.
// The target is runtime config: set NUXT_API_ORIGIN, no rebuild needed.
// Django's rate limits need the real client address, sent with a shared secret
// (ADR 0012); the client's own copies of these headers are overwritten.
import { handleWixEvent } from '../../wix/event'
import { placeholderResponse } from '../../wix/placeholder'

export default defineEventHandler(async (event) => {
  const { apiOrigin, proxySecret, trustXForwardedFor, shopBackend, wixClientId, public: { siteUrl } } = useRuntimeConfig(event)
  // Wix as the shop backend (ADR 0030): catalogue, search, cart and checkout come from
  // Wix; everything else (legal pages, withdrawal button) still goes to our API.
  if (shopBackend === 'wix') {
    if (!wixClientId) {
      setResponseStatus(event, 503)
      return { detail: 'Wix ist nicht eingerichtet (NUXT_WIX_CLIENT_ID fehlt).' }
    }
    const body = await handleWixEvent(event, { wixClientId: String(wixClientId), siteUrl })
    if (body !== undefined) return body
    // Wix alone, without our API (ADR 0032): placeholders instead of a failing proxy.
    if (!apiOrigin) {
      const res = placeholderResponse(event.path)
      setResponseStatus(event, res.status)
      return res.body
    }
  }
  const ip = clientIp(
    getRequestHeader(event, 'x-forwarded-for'),
    event.node.req.socket.remoteAddress || '',
    String(trustXForwardedFor) === 'true',
  )
  return proxyRequest(event, `${apiOrigin}${event.path}`, {
    headers: {
      'x-klarfon-client-ip': ip,
      'x-klarfon-proxy-secret': String(proxySecret || ''),
    },
  })
})
