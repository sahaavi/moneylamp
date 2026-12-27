/** Good guesses from the browser, so a new person has less to fill in. */
const EURO = ['AT', 'BE', 'CY', 'DE', 'EE', 'ES', 'FI', 'FR', 'GR', 'HR', 'IE', 'IT', 'LT', 'LU', 'LV', 'MT', 'NL', 'PT', 'SI', 'SK']
const CURRENCIES: Record<string, string> = {
  AE: 'AED', AU: 'AUD', BD: 'BDT', BR: 'BRL', CA: 'CAD', CH: 'CHF', CN: 'CNY', CZ: 'CZK', DK: 'DKK',
  GB: 'GBP', HK: 'HKD', HU: 'HUF', ID: 'IDR', IL: 'ILS', IN: 'INR', JP: 'JPY', KR: 'KRW', MX: 'MXN',
  MY: 'MYR', NO: 'NOK', NZ: 'NZD', PH: 'PHP', PK: 'PKR', PL: 'PLN', SE: 'SEK', SG: 'SGD', TH: 'THB',
  TR: 'TRY', US: 'USD', VN: 'VND', ZA: 'ZAR',
}

export function region(language = navigator.language) {
  return new Intl.Locale(language).maximize().region ?? 'US'
}

export function homeCurrency(country = region()) {
  return EURO.includes(country) ? 'EUR' : (CURRENCIES[country] ?? 'USD')
}

/** What people call the account for daily use. */
export function dailyAccount(country = region()) {
  if (country === 'US') return 'Checking'
  return country === 'CA' ? 'Chequing' : 'Bank account'
}

export const timeZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone

/** For a picker: "CAD · Canadian Dollar". */
export function currencyChoices() {
  const names = new Intl.DisplayNames(undefined, { type: 'currency' })
  return Intl.supportedValuesOf('currency').map((code) => ({ value: code, name: `${code} · ${names.of(code) ?? code}` }))
}
