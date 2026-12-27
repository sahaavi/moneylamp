import { expect, test } from 'vitest'
import { deviceName } from './device'

test('a browser is named the way people know it', () => {
  const chrome = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36'
  const phone = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1'
  expect(deviceName(chrome)).toBe('Chrome on Windows')
  expect(deviceName(`${chrome} Edg/140.0.0.0`)).toBe('Edge on Windows')
  expect(deviceName(phone)).toBe('Safari on iPhone')
  expect(deviceName('curl/8')).toBe('A browser')
})
