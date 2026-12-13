export default defineNuxtConfig({
  compatibilityDate: '2026-10-01',
  telemetry: false,
  devtools: { enabled: false },
  modules: ['@nuxtjs/i18n', '@sentry/nuxt/module'],
  // Error reporting (ADR 0014). Build-time options only: no telemetry to Sentry and no
  // source map upload (needs an auth token at build time; can come later).
  sentry: { telemetry: false, sourcemaps: { disable: true } },
  css: ['~/assets/css/tokens.css', '~/assets/css/base.css'],
  // Brotli and gzip copies of the built files; the server picks one by Accept-Encoding.
  // Cloudflare options only take effect with NITRO_PRESET=cloudflare_module (ADR 0032):
  // Nitro then writes the Workers config, merged with wrangler.jsonc.
  nitro: {
    compressPublicAssets: { gzip: true, brotli: true },
    cloudflare: { deployConfig: true, nodeCompat: true },
  },
  app: {
    head: {
      htmlAttrs: { lang: 'de' },
      meta: [{ name: 'viewport', content: 'width=device-width, initial-scale=1' }],
    },
  },
  // German has no prefix; /en and /ar come later (ADR 0002). Texts: i18n/locales/.
  i18n: {
    strategy: 'prefix_except_default',
    defaultLocale: 'de',
    locales: [{ code: 'de', language: 'de-DE', name: 'Deutsch', file: 'de.json' }],
    detectBrowserLanguage: false,
  },
  runtimeConfig: {
    // Server only. Override with NUXT_API_ORIGIN.
    apiOrigin: 'http://localhost:8000',
    // NUXT_PROXY_SECRET (same value as Django's PROXY_SECRET), NUXT_TRUST_X_FORWARDED_FOR
    // (true on Render), NUXT_REDIRECT_HOSTS (comma list, 301 to siteUrl), NUXT_HSTS_SECONDS,
    // NUXT_CSP_IMG_SRC (extra image origin, local Docker only).
    proxySecret: '',
    // NUXT_SHOP_BACKEND: "klarfon" (our Django API, default) or "wix" (ADR 0030), with
    // NUXT_WIX_CLIENT_ID from the Wix Headless project (a visitor client ID, not secret).
    shopBackend: 'klarfon',
    wixClientId: '',
    trustXForwardedFor: 'false',
    redirectHosts: '',
    hstsSeconds: '0',
    cspImgSrc: '',
    // NUXT_PUBLIC_SITE_URL, NUXT_PUBLIC_INDEXABLE (false on staging),
    // NUXT_PUBLIC_SENTRY_DSN and NUXT_PUBLIC_SENTRY_ENVIRONMENT (empty DSN = off).
    public: {
      siteUrl: 'http://localhost:3000',
      indexable: 'true',
      sentry: { dsn: '', environment: '' },
      // NUXT_PUBLIC_PAYMENT_METHODS: badges in the footer; list only what Stripe offers.
      paymentMethods: 'Visa,Mastercard',
    },
  },
})
