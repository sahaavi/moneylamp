import type { Entry, Group, SharedEntry } from './types'

/** Names of a group as a sentence says them. */
export const subject = (name: string) => (name === 'me' ? 'You' : name)
const object = (name: string) => (name === 'me' ? 'you' : name)

/** "Sam paid you", for money that settles what was open. */
export const paidTitle = (from: string, to: string) => `${subject(from)} paid ${object(to)}`

/** What this person owes of a shared entry, or nothing when it is not shared. */
export function partOf({ kind, split }: Entry) {
  if (!split || kind === 'transfer') return undefined
  return split.shares.find(({ name }) => name === 'me')?.amount ?? '0'
}

/** "Sam owes you 600.00" is a payment to make, seen from this person. */
export const myPayments = (group: Group) => group.payments.filter(({ me }) => me !== null)

export const otherOf = ({ from, to, me }: Group['payments'][number]) => (me === 'pays' ? to : from)

/** "Sam owes you" or "You owe Mia". */
export const owesTitle = (payment: Group['payments'][number]) =>
  payment.me === 'pays' ? `You owe ${payment.to}` : `${payment.from} owes you`

/** What others recorded and this person has not answered yet: the group counts it, their own book does not. */
export function openIn(group: Group | undefined, balance: string) {
  const open = group ? Math.abs(Number(group.balance) - Number(balance)) : 0
  return open < 0.001 ? undefined : String(Number(open.toFixed(3)))
}

/** A shared entry names everyone. For the person at the screen, their own name becomes "me". */
export function seenBy(group: Group, entry: SharedEntry) {
  const own = group.people.find(({ me }) => me)?.name
  const people = entry.for.map((name) => (name === own ? 'me' : name))
  const paidBy = entry.i_paid ? 'me' : entry.paid_by
  const concerned = entry.i_paid || people.includes('me')
  return {
    title: entry.kind === 'transfer' ? paidTitle(paidBy, people[0] ?? '') : entry.name || 'No name',
    detail: entry.kind === 'transfer' ? '' : `${subject(paidBy)} paid · ${people.length > 1 ? `split ${people.length} ways` : `for ${people[0] === 'me' ? 'you' : people[0]}`}`,
    /** It waits under "To check" until this person says which account it was. */
    asked: entry.entry === null && (entry.i_paid || (entry.kind === 'transfer' && concerned)),
  }
}
