import { expect, test } from 'vitest'
import { worthOf } from './accounts'

test('what is owed counts against you, also when a card is overpaid', () => {
  expect(worthOf({ balance: '310.00', owed: true })).toBe('-310.00')
  expect(worthOf({ balance: '-20.00', owed: true })).toBe('20.00')
  expect(worthOf({ balance: '0.00', owed: true })).toBe('0.00')
  expect(worthOf({ balance: '-5.00', owed: false })).toBe('-5.00')
})
