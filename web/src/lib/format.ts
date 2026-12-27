/** Amounts arrive as exact text such as "1450.00". They are formatted as text, never as floats. */
export function money(amount: string, currency: string, home: string | undefined) {
  return new Intl.NumberFormat(undefined, {
    style: 'currency',
    currency,
    currencyDisplay: currency === home ? 'narrowSymbol' : 'code',
  }).format(amount as Intl.StringNumericLiteral)
}

/** The same without cents, for large figures and chart labels. */
export function wholeMoney(amount: string | number, currency: string) {
  return new Intl.NumberFormat(undefined, {
    style: 'currency',
    currency,
    currencyDisplay: 'narrowSymbol',
    maximumFractionDigits: 0,
  }).format(amount as number)
}

/** "2026-12-26" is a calendar day, so it must not move with the time zone. */
function day(iso: string) {
  const [year = 1970, month = 1, date = 1] = iso.split('-').map(Number)
  return new Date(year, month - 1, date)
}

const thisYear = new Date().getFullYear()

export function shortDate(iso: string) {
  const date = day(iso)
  const year = date.getFullYear() === thisYear ? undefined : 'numeric'
  return date.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year })
}

/** "4 Dec to 8 Dec", or the one day that is known. */
export function eventDays({ from, to }: { from: string | null; to: string | null }) {
  return [from, to].filter((iso) => iso !== null).map(shortDate).join(' to ')
}

export function dayTitle(iso: string) {
  return day(iso).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })
}

/** "today", "3 days ago": good enough for "when was it last used?" */
export function ago(at: string | number) {
  const days = Math.round((new Date(at).getTime() - Date.now()) / 86_400_000)
  return new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' }).format(days, 'day')
}

/** A moment, such as when an entry was added. */
export function shortTime(at: string) {
  return new Date(at).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
}

export function monthName(month: string) {
  const date = day(`${month}-01`)
  const year = date.getFullYear() === thisYear ? undefined : 'numeric'
  return date.toLocaleDateString(undefined, { month: 'long', year })
}

export function shortMonth(month: string) {
  return day(`${month.slice(0, 7)}-01`).toLocaleDateString(undefined, { month: 'short' })
}

export function daysIn(month: string) {
  const [year = 1970, number = 1] = month.split('-').map(Number)
  return new Date(year, number, 0).getDate()
}

export function addMonths(month: string, count: number) {
  const [year = 1970, number = 1] = month.split('-').map(Number)
  const index = year * 12 + number - 1 + count
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, '0')}`
}

export function isoDay(date = new Date()) {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}
