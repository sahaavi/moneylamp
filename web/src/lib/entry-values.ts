import { isoDay } from './format'
import type { Check, Entry, SplitLine } from './types'

export type Kind = 'expense' | 'income' | 'transfer' | 'refund'

/** Who shares it. "me" is the person at the screen. `amounts` is for a split that is not equal. */
export type SplitValues = { group: number; paid_by: string; people: string[]; amounts: Record<string, string> | null }

/** What the form holds. Everything is text, exactly as typed. */
export type EntryValues = {
  kind: Kind
  amount: string
  account: string
  to_account: string
  to_amount: string
  home_amount: string
  date: string
  merchant: string
  category: string | null
  lines: SplitLine[] | null
  note: string
  event: string
  split: SplitValues | null
}

export const emptyValues = (account = ''): EntryValues => ({
  kind: 'expense', amount: '', account, to_account: '', to_amount: '', home_amount: '',
  date: isoDay(), merchant: '', category: null, lines: null, note: '', event: '', split: null,
})

function splitOf({ kind, split }: Entry): SplitValues | null {
  if (!split || kind === 'transfer') return null
  const { group_id, paid_by, shares } = split
  const equal = shares.every(({ weight }) => weight === shares[0]?.weight)
  const amounts = equal ? null : Object.fromEntries(shares.map(({ name, amount }) => [name, amount]))
  return { group: group_id, paid_by, people: shares.map(({ name }) => name), amounts }
}

export function valuesOf(entry: Entry): EntryValues {
  const split = (entry.lines?.length ?? 0) > 1
  // What someone else paid is on no account of this person, and the amount is what that one paid.
  const byOther = entry.split && entry.kind !== 'transfer' && entry.split.paid_by !== 'me'
  return {
    kind: entry.kind as Kind,
    amount: byOther ? (entry.split?.total ?? '') : entry.amount,
    account: byOther ? '' : entry.account,
    to_account: entry.to_account ?? '',
    to_amount: entry.to_currency && entry.to_currency !== entry.currency ? (entry.to_amount ?? '') : '',
    home_amount: entry.home_amount ?? '',
    date: entry.date,
    merchant: entry.merchant,
    category: split ? null : (entry.category ?? null),
    lines: split ? (entry.lines ?? []).map(({ category, amount }) => ({ category, amount })) : null,
    note: entry.note,
    event: entry.event ?? '',
    split: splitOf(entry),
  }
}

/** A waiting row speaks from its own account. A transfer may start or end there. */
export function valuesOfCheck({ row, account: own }: Check): EntryValues {
  const account = own ?? ''
  const amount = row.amount ?? ''
  const other = row.other_amount ?? ''
  return {
    ...emptyValues(account),
    kind: (row.kind ?? 'expense') as Kind,
    amount: row.from_account && other ? other : amount,
    to_amount: row.from_account && other ? amount : other,
    home_amount: row.home_amount ?? '',
    account: row.from_account ?? account,
    to_account: row.to_account ?? (row.from_account ? account : ''),
    date: row.date ?? isoDay(),
    merchant: row.merchant ?? '',
    category: row.category ?? null,
    lines: row.lines ?? null,
    note: row.note ?? '',
    event: row.event ?? '',
    split: row.split ? splitOfRow(row.split) : null,
  }
}

function splitOfRow(split: NonNullable<Check['row']['split']>): SplitValues {
  const amounts = 'amounts' in split ? split.amounts : null
  return { group: split.group, paid_by: split.paid_by, people: Object.keys('parts' in split ? split.parts : split.amounts), amounts }
}

/** The other way round: the form as a change of a waiting row of this account. */
export function rowOf(values: EntryValues, account: string) {
  const { account: from = '', to_account, to_amount, ...rest } = bodyOf(values)
  if (values.kind !== 'transfer') return { split: null, ...rest, lines: values.lines }
  const arrives = to_account === account && from !== account
  return {
    ...rest,
    amount: (arrives && to_amount) || values.amount,
    from_account: arrives ? from : null,
    to_account: arrives ? null : to_account,
    other_amount: (arrives ? to_amount && values.amount : to_amount) || null,
  }
}

function splitBody({ group, paid_by, people, amounts }: SplitValues) {
  const parts = Object.fromEntries(people.map((name) => [name, '1']))
  const given = Object.entries(amounts ?? {}).filter(([, amount]) => Number(amount.replace(',', '.')) !== 0)
  return { group, paid_by, ...(amounts ? { amounts: Object.fromEntries(given) } : { parts }) }
}

/** Only the fields that belong to this kind of entry, and none that are empty. */
export function bodyOf(values: EntryValues) {
  const { kind, amount, account, date, merchant, note, category, lines, to_account, to_amount, home_amount, event, split } = values
  const shared = kind === 'expense' || kind === 'refund' ? split : null
  const mine = !shared || shared.paid_by === 'me'
  return {
    kind, amount, date, merchant, note, event: event || null,
    ...(mine && { account }),
    ...(mine && home_amount && { home_amount }),
    ...(shared && { split: splitBody(shared) }),
    ...(kind === 'transfer' && { to_account, to_amount: to_amount || undefined }),
    ...(kind !== 'transfer' && (lines ? { lines } : category && { category })),
  }
}

/** An entry that exists says it, too, when it has no category or no parts. */
function fullBody(values: EntryValues): Record<string, unknown> {
  const { category, lines } = values
  return { split: null, ...bodyOf(values), ...(values.kind !== 'transfer' && { category: lines ? undefined : category, lines }) }
}

/** For an edit: what differs from the start, so the app keeps everything else as it was. */
export function changesOf(start: EntryValues, values: EntryValues) {
  const before = fullBody(start)
  const after = fullBody(values)
  const changed = Object.keys(after).filter((name) => JSON.stringify(after[name]) !== JSON.stringify(before[name]))
  // What arrived belongs to what was sent, so the two always travel together.
  const moved = changed.some((name) => ['amount', 'account', 'to_account'].includes(name))
  if (moved && after.to_amount) changed.push('to_amount')
  // The same with parts that are not equal: what the form shows is what counts.
  if (moved && values.split?.amounts) changed.push('split')
  return Object.fromEntries(changed.map((name) => [name, after[name]]))
}
