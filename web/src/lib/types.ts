export type Me = {
  signed_in: boolean
  can_sign_up?: boolean
  invited?: boolean
  /** A new app that others can reach: the first person needs the link from the server's log. */
  needs_link?: boolean
  email?: string
  book?: { name: string; home_currency: string; time_zone: string; currency_locked: boolean } | null
  /** A place in a group that waits for this person. */
  invitation?: { group: string; currency: string; from: string } | null
  last_backup?: string | null
}

export type AccountKind = 'chequing' | 'savings' | 'cash' | 'card' | 'loan' | 'investment' | 'other' | 'group'

export type Account = {
  id: number
  name: string
  kind: AccountKind
  currency: string
  balance: string
  home_balance: string
  owed: boolean
  closed: boolean
  entry_count: number
  last_entry: string | null
  /** Only for investments: what was moved into it, and the day its value was last given. */
  put_in?: string
  valued_on?: string | null
}

export type Accounts = {
  accounts: Account[]
  totals: { own: string; owe: string; net: string }
  currency: string
}

export type EntryKind = 'expense' | 'income' | 'refund' | 'transfer' | 'opening' | 'correction'

export type SplitLine = { category: string | null; amount: string }

export type Entry = {
  id: number
  date: string
  kind: EntryKind
  merchant: string
  note: string
  bank_text: string
  account: string
  amount: string
  currency: string
  home_amount?: string
  original?: { amount: string; currency: string }
  to_account?: string
  to_amount?: string
  to_currency?: string
  category?: string | null
  event?: string
  lines?: SplitLine[]
  split?: EntrySplit
}

/** Who paid and who owes what. The person who reads it is called "me". */
export type EntrySplit = {
  group: string
  group_id: number
  paid_by: string
  total: string
  currency: string
  shares: { name: string; amount: string; weight: number }[]
  added_by: string
}

export type Group = {
  id: number
  name: string
  currency: string
  balance: string
  people: { id: number; name: string; me: boolean; joined: boolean; balance: string }[]
  /** As few payments as possible until everyone is even. */
  payments: { from: string; to: string; amount: string; me: 'pays' | 'gets' | null }[]
}

export type SharedEntry = {
  id: number
  /** The person's own record of it, if there is one. */
  entry: number | null
  date: string
  kind: 'expense' | 'refund' | 'transfer'
  name: string
  amount: string
  paid_by: string
  i_paid: boolean
  for: string[]
  my_part: string
}

export type GroupPage = Group & { entries: SharedEntry[]; count: number }

export type Category = {
  id: number
  name: string
  group: string
  kind: 'expense' | 'income'
  hidden: boolean
}

export type Agent = {
  id: number
  name: string
  mode: 'read' | 'ask' | 'record'
  created_at: string
  expires_at: string
  last_used_at: string | null
}

export type SummaryRow = { name: string; group?: string; amount: string; before?: string }

type Totals = { from: string; to: string; spent: string; income: string; left: string }

export type Summary = Totals & {
  currency: string
  rows: SummaryRow[]
  not_shown?: { groups: number; amount: string }
  before?: Totals
}

export type Worth = {
  currency: string
  rows: { date: string; net: string; own: string; owe: string }[]
}

export type Entries = {
  entries: Entry[]
  next: string | null
  totals: { spent: string; income: string }
}

export type Check = {
  id: number
  why: 'duplicate' | 'other_side' | 'unsure' | 'pending' | 'future' | 'approve' | 'account'
  ask: string
  /** Missing when someone else recorded it, and the person says which account it was. */
  account: string | null
  currency: string
  row: Partial<Record<
    'date' | 'kind' | 'amount' | 'other_amount' | 'home_amount' | 'description' | 'merchant' | 'category' | 'from_account' | 'to_account' | 'note' | 'event' | 'person',
    string
  >> & { lines?: SplitLine[]; split?: { group: number; paid_by: string } & ({ parts: Record<string, string> } | { amounts: Record<string, string> }) }
  match?: Entry
  by: string
}

/** Every change gives the number of the action, which can be undone. */
export type Changed = { id: number; action: number }

export type HistoryStep = { action: number; kind: 'add' | 'edit' | 'delete' | 'undo'; by: string; at: string }

export type Balances = { currency: string; rows: { date: string; balance: string; put_in?: string }[] }

export type Every = 'week' | '2 weeks' | 'month' | 'quarter' | 'year'

export type Bill = {
  shop: string
  name: string
  every: Every
  amount: string
  currency: string
  /** What it was before it went up. */
  before: string | null
  last: string
  /** Null when it seems to have stopped. */
  next: string | null
}

export type Bills = { currency: string; monthly: string; bills: Bill[]; found: Bill[]; enough_history: boolean }

/** Something in a month that is worth a look. */
export type LookCard = {
  kind: 'bill' | 'category' | 'purchase'
  name: string
  category?: string
  amount: string
  usual: string
  currency?: string
}

export type Look = { months_used: number; currency: string; cards: LookCard[] }

export type PlanRow = {
  category: string
  amount: string
  carry: boolean
  /** What the months before left over, or took too much. */
  carried: string
  spent: string
  left: string
}

type Spent = { name: string; spent: string }

export type Plan = {
  month: string
  currency: string
  planned: string
  spent: string
  left: string
  all_spent: string
  rows: PlanRow[]
  outside: Spent[]
  events: Spent[]
}

export type BookEvent = {
  id: number
  name: string
  from: string | null
  to: string | null
  budget: string | null
  spent: string
  left: string | null
  entries: number
  in_plan: boolean
  hidden: boolean
}

export type SignInMethod =
  | { type: 'totp'; created_at: number }
  | { type: 'recovery_codes'; unused_code_count: number }
  | { type: 'webauthn'; id: number; name: string; created_at: number; last_used_at: number | null }

export type Device = { id: number; user_agent: string; ip: string; created_at: number; is_current: boolean }
