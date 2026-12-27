import { describe, expect, it } from 'vitest'
import { dailyAccount, homeCurrency, region } from './region'

describe('guesses from the browser', () => {
  it('reads the country, also when only a language is given', () => {
    expect(region('fr-CA')).toBe('CA')
    expect(region('de')).toBe('DE')
  })
  it('suggests a currency, dollars when nothing fits', () => {
    expect(['CA', 'DE', 'JP', 'XX'].map(homeCurrency)).toEqual(['CAD', 'EUR', 'JPY', 'USD'])
  })
  it('names the daily account the local way', () => {
    expect(['US', 'CA', 'GB'].map(dailyAccount)).toEqual(['Checking', 'Chequing', 'Bank account'])
  })
})
