// Pure helpers for the edge middleware (ADR 0012, 0014). No Nuxt imports, so the
// unit tests can load this file directly.

// The address Render saw is the last X-Forwarded-For entry; earlier ones come from
// the client and can be forged.
export function clientIp(forwardedFor: string | undefined, remote: string, trustForwarded: boolean): string {
  if (trustForwarded && forwardedFor) {
    const last = forwardedFor.split(',').pop()?.trim()
    if (last) return last
  }
  return remote
}

// 301 target for the other shop domains (klarfon.com, www.*), else null.
export function canonicalRedirect(host: string, path: string, siteUrl: string, redirectHosts: string): string | null {
  if (path === '/healthz') return null
  const hosts = redirectHosts.split(',').map((h) => h.trim().toLowerCase()).filter(Boolean)
  if (!hosts.includes(host.toLowerCase())) return null
  return siteUrl.replace(/\/+$/, '') + path
}

// Nuxt hydration and inlined styles need 'unsafe-inline'; no other origins may run
// scripts. Product images come from the API domain, hence https: for images;
// extraImgSrc adds an origin such as http://localhost:8000 for local Docker;
// errorReportOrigin is the Sentry ingest origin (sentryOrigin) when reporting is on.
export function securityHeaders(
  hstsSeconds: number,
  extraImgSrc = '',
  errorReportOrigin = '',
): Record<string, string> {
  const csp = [
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline'",
    "style-src 'self' 'unsafe-inline'",
    `img-src 'self' data: https:${extraImgSrc ? ` ${extraImgSrc}` : ''}`,
    "font-src 'self'",
    `connect-src 'self'${errorReportOrigin ? ` ${errorReportOrigin}` : ''}`,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join('; ')
  const headers: Record<string, string> = {
    'Content-Security-Policy': csp,
    'X-Frame-Options': 'DENY',
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'strict-origin-when-cross-origin',
    'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=()',
  }
  if (hstsSeconds > 0) headers['Strict-Transport-Security'] = `max-age=${hstsSeconds}`
  return headers
}

// The ingest origin of a Sentry DSN (https://<key>@<host>/<project>), for the CSP.
export function sentryOrigin(dsn: string): string {
  try {
    const url = new URL(dsn)
    return url.protocol === 'https:' ? url.origin : ''
  } catch {
    return ''
  }
}
