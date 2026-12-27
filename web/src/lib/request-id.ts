/** Sent with each new entry, so a repeated click or a lost answer never records it twice. */
export function requestId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
}
