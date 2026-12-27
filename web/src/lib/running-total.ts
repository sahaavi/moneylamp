import { daysIn } from './format'
import type { SummaryRow } from './types'

export type RunningDay = { day: number; now: number | null; before: number | null }

function runningTotals(rows: SummaryRow[], days: number) {
  const byDay = new Map(rows.map((row) => [Number(row.name.slice(8)), Number(row.amount)]))
  let total = 0
  return Array.from({ length: days }, (_, index) => {
    total += byDay.get(index + 1) ?? 0
    return Math.round(total * 100) / 100
  })
}

/** Spent so far on every day, next to the month before. Only for drawing: figures come exact. */
export function compareDays(month: string, until: number, now: SummaryRow[], monthBefore: string, before: SummaryRow[]) {
  const present = runningTotals(now, daysIn(month))
  const earlier = runningTotals(before, daysIn(monthBefore))
  const known = before.length > 0
  return Array.from({ length: Math.max(present.length, earlier.length) }, (_, index): RunningDay => ({
    day: index + 1,
    now: index < until ? (present[index] ?? null) : null,
    before: known ? (earlier[index] ?? null) : null,
  }))
}
