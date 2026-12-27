import { describe, expect, it } from 'vitest'
import { addMonths, isoDay, money, shortDate, wholeMoney } from './format'

describe('money', () => {
  it('keeps every cent of a large amount', () => {
    expect(money('90071992547409.93', 'CAD', 'CAD')).toContain('90,071,992,547,409.93')
  })
  it('knows how many decimals a currency has', () => {
    expect(money('1200', 'JPY', 'JPY')).toMatch(/1,200$/)
    expect(money('1.250', 'KWD', 'KWD')).toContain('1.250')
  })
  it('names a foreign currency by its code', () => {
    expect(money('5.00', 'USD', 'CAD')).toContain('USD')
    expect(money('5.00', 'CAD', 'CAD')).toBe('$5.00')
  })
  it('drops cents only where asked', () => {
    expect(wholeMoney('2553.86', 'CAD')).toBe('$2,554')
  })
})

describe('dates', () => {
  it('shows the calendar day in every time zone', () => {
    expect(shortDate('2020-12-26')).toContain('26')
  })
  it('moves over the end of a year', () => {
    expect(addMonths('2026-12', 1)).toBe('2027-01')
    expect(addMonths('2026-01', -1)).toBe('2025-12')
    expect(isoDay(new Date(2026, 0, 5))).toBe('2026-01-05')
  })
})
