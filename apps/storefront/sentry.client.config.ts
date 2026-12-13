// Browser errors to Sentry (EU), only when NUXT_PUBLIC_SENTRY_DSN is set (ADR 0014).
// No tracing, no session replay, no personal data; URLs lose their query strings.
import * as Sentry from '@sentry/nuxt'

import { SENTRY_DATA_COLLECTION, scrubBreadcrumb, scrubEvent } from './app/utils/privacy'

const { dsn, environment } = useRuntimeConfig().public.sentry

if (dsn) {
  Sentry.init({
    dsn,
    environment: environment || 'production',
    dataCollection: SENTRY_DATA_COLLECTION,
    beforeSend: (event) => scrubEvent(event),
    beforeBreadcrumb: (crumb) => scrubBreadcrumb(crumb),
  })
}
