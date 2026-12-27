import { Banknote, CreditCard, HandCoins, Landmark, type LucideIcon, PiggyBank, TrendingUp, Users, Wallet } from 'lucide-react'
import { dailyAccount } from './region'
import type { Account, AccountKind } from './types'

export const ACCOUNT_KINDS: { kind: AccountKind; name: string; icon: LucideIcon; owed?: boolean }[] = [
  { kind: 'chequing', name: dailyAccount(), icon: Landmark },
  { kind: 'card', name: 'Credit card', icon: CreditCard, owed: true },
  { kind: 'savings', name: 'Savings', icon: PiggyBank },
  { kind: 'cash', name: 'Cash', icon: Banknote },
  { kind: 'investment', name: 'Investments', icon: TrendingUp },
  { kind: 'loan', name: 'Loan', icon: HandCoins, owed: true },
  { kind: 'other', name: 'Other', icon: Wallet },
]

const GROUP = { kind: 'group' as const, name: 'Shared', icon: Users, owed: false }

export function accountKind(kind: AccountKind) {
  if (kind === 'group') return GROUP
  return ACCOUNT_KINDS.find((known) => known.kind === kind) ?? { kind, name: 'Other', icon: Wallet, owed: false }
}

export const ACCOUNT_GROUPS: { name: string; kinds: AccountKind[] }[] = [
  { name: 'Cash and savings', kinds: ['chequing', 'savings', 'cash', 'other'] },
  { name: 'Cards and loans', kinds: ['card', 'loan'] },
  { name: 'Investments', kinds: ['investment'] },
  { name: 'Shared', kinds: ['group'] },
]

/** Where money can be. A group only says who owes whom. */
export const ownAccounts = (accounts: Account[]) => accounts.filter(({ closed, kind }) => !closed && kind !== 'group')

/** In a list, what is owed has a minus, so the rows add up to the net worth. */
export function worthOf({ balance, owed }: Pick<Account, 'balance' | 'owed'>) {
  if (!owed || !Number(balance)) return balance
  return balance.startsWith('-') ? balance.slice(1) : `-${balance}`
}
