/**
 * Status for a page whose data could not be loaded. Only a real 404 from the API
 * (or a record that is simply not there) means "page not found"; aborted requests,
 * network errors and server errors are temporary (503), so a dropped connection
 * never shows "Seite nicht gefunden" and crawlers do not drop the page.
 */
export function pageErrorStatus(
  error: { statusCode?: number } | null | undefined,
  { missing = false }: { missing?: boolean } = {},
): 404 | 503 {
  if (error) return error.statusCode === 404 ? 404 : 503
  return missing ? 404 : 503
}

interface FetchState { status: { value: string }, refresh?: () => Promise<unknown> }

/**
 * Nuxt 4 cancels a request when the same data is requested again (or the page
 * unmounts) and leaves it "idle", with neither data nor error. That is not "not
 * found": ask once more before deciding (ADR 0028).
 */
export async function retryIfCancelled(state: Required<FetchState>): Promise<void> {
  if (state.status.value === 'idle') await state.refresh()
}

/** Empty data is a missing record only when the request actually finished. */
export function isMissing(status: FetchState['status']): boolean {
  return status.value === 'success'
}

/** Still cancelled after the retry: the user has already gone on to another page. */
export function isCancelled(status: FetchState['status']): boolean {
  return status.value === 'idle'
}

/**
 * Error for a page that is being left. Not fatal, so it never puts a full-page
 * error over the page the user went on to.
 */
export function leftPageError() {
  return { statusCode: 503, fatal: false }
}
