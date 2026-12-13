// Server (SSR and API proxy) errors to Sentry. Sentry starts before the runtime
// config exists, so it reads the environment directly (Sentry's Nuxt docs).
import * as Sentry from '@sentry/nuxt'

import { SENTRY_DATA_COLLECTION, scrubBreadcrumb, scrubEvent } from './app/utils/privacy'

// No Node type definitions in this project, hence the cast.
const env = (globalThis as unknown as { process: { env: Record<string, string | undefined> } }).process.env
const dsn = env.NUXT_PUBLIC_SENTRY_DSN

if (dsn) {
  Sentry.init({
    dsn,
    environment: env.NUXT_PUBLIC_SENTRY_ENVIRONMENT || 'production',
    dataCollection: SENTRY_DATA_COLLECTION,
    beforeSend: (event) => scrubEvent(event),
    beforeBreadcrumb: (crumb) => scrubBreadcrumb(crumb),
  })
}
