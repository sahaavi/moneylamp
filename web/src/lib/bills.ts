import { call } from './api'
import type { Every } from './types'

export const EVERY: { value: Every; name: string }[] = [
  { value: 'week', name: 'Every week' },
  { value: '2 weeks', name: 'Every 2 weeks' },
  { value: 'month', name: 'Every month' },
  { value: 'quarter', name: 'Every 3 months' },
  { value: 'year', name: 'Every year' },
]

export const everyName = (every: Every) => EVERY.find(({ value }) => value === every)?.name ?? ''

/** How often the bill of a shop comes, "never" for no bill, or null for "I have not said". */
export const sayBill = (shop: string, every: Every | 'never' | null) => call('PUT', 'bills', { shop, every })
