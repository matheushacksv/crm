/**
 * Returns `target` only if it is a same-site path (starts with a single "/"),
 * otherwise `fallback`. Prevents open redirects through `?redirect=`.
 */
export function safeRedirect(target: unknown, fallback = '/'): string {
  if (Array.isArray(target)) target = target[0]
  if (typeof target !== 'string') return fallback
  // "//host" and "/\host" are treated as absolute URLs by browsers.
  if (!target.startsWith('/') || target.startsWith('//') || target.startsWith('/\\')) return fallback
  // Reject control characters (e.g. "/\t/host" is normalised to "//host").
  // eslint-disable-next-line no-control-regex -- intentionally matching control characters
  if (/[\u0000-\u001f\u007f]/.test(target)) return fallback
  return target
}
