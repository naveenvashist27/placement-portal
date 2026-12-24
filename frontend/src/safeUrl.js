// Only follow http(s) links stored by staff; anything else (javascript:, data:) is dropped.
export function safeUrl(url) {
  try {
    const u = new URL(url)
    return u.protocol === 'http:' || u.protocol === 'https:' ? u.href : null
  } catch {
    return null
  }
}
