import { expect, it } from 'vitest'
import { compareDays } from './running-total'

const row = (name: string, amount: string) => ({ name, amount })

it('adds up day by day and stops today', () => {
  const now = [row('2027-02-01', '10.10'), row('2027-02-03', '-0.10')]
  const before = [row('2027-01-31', '5')]
  const days = compareDays('2027-02', 3, now, '2027-01', before)
  expect(days).toHaveLength(31)
  expect(days.slice(0, 4).map(({ now: value }) => value)).toEqual([10.1, 10.1, 10, null])
  expect(days[30]).toEqual({ day: 31, now: null, before: 5 })
})

it('leaves the month before out when it is empty', () => {
  expect(compareDays('2027-02', 3, [], '2027-01', [])[0]?.before).toBeNull()
})
