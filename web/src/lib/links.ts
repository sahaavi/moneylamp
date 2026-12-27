import type { SummaryRow } from './types'

/** What the address and the app say for "without a category" or "without a name". */
export const NONE = 'none'

/** A row of a summary as a filter. The row for everything without a name has an empty group. */
export const filterOf = (row: SummaryRow) => (row.group === '' ? NONE : row.name)

/** The list of entries, filtered. */
export function activityLink(filters: Partial<Record<'month' | 'category' | 'shop' | 'event', string>>) {
  return `/activity?${new URLSearchParams(filters)}`
}
