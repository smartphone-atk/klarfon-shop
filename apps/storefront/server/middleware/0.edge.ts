// Runs first: canonical domain redirect and security headers (ADR 0012, 0014).
export default defineEventHandler((event) => {
  const config = useRuntimeConfig(event)
  const target = canonicalRedirect(
    getRequestHost(event, { xForwardedHost: false }),
    event.path,
    config.public.siteUrl,
    String(config.redirectHosts || ''),
  )
  if (target) return sendRedirect(event, target, 301)
  if (import.meta.dev) return
  setResponseHeaders(
    event,
    securityHeaders(
      Number(config.hstsSeconds) || 0,
      String(config.cspImgSrc || ''),
      sentryOrigin(String(config.public.sentry?.dsn || '')),
    ),
  )
})
