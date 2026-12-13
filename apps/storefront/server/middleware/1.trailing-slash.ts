// One URL per page: redirect "/path/" to "/path" (301), keeping the query.
// The API proxy is excluded because Django's URLs end with a slash.
export default defineEventHandler((event) => {
  const [path, query] = event.path.split('?', 2) as [string, string | undefined]
  if (path === '/' || !path.endsWith('/') || path.startsWith('/api/')) return
  const target = path.replace(/\/+$/, '') + (query ? `?${query}` : '')
  return sendRedirect(event, target || '/', 301)
})
