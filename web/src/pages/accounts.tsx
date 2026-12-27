import { Plus, Wallet } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { AddAccount } from '@/components/account-sheet'
import { HaveOweBar } from '@/components/charts/two-part-bar'
import { ValueLine } from '@/components/charts'
import { Money } from '@/components/money'
import { Page, Section } from '@/components/page'
import { Empty, Failed, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { ACCOUNT_GROUPS, accountKind, worthOf } from '@/lib/accounts'
import { shortDate, wholeMoney } from '@/lib/format'
import { useAccounts, useGroups, useHome, useWorth } from '@/lib/queries'
import { openIn } from '@/lib/shared'
import type { Account } from '@/lib/types'

function AccountRow({ account }: { account: Account }) {
  const home = useHome()
  const { icon: Icon } = accountKind(account.kind)
  const { data: groups } = useGroups()
  const seen = account.valued_on ?? account.last_entry
  const open = openIn(groups?.find(({ id }) => id === account.id), account.balance)
  return (
    <Link to={account.kind === 'group' && !account.closed ? `/shared/${account.id}` : `/accounts/${account.id}`}
      className="flex items-center gap-3 rounded-lg px-4 py-3 outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring">
      <span className="grid size-9 shrink-0 place-items-center rounded-full bg-accent text-accent-foreground"><Icon aria-hidden className="size-4" /></span>
      <span className="min-w-0 grow">
        <span className="block truncate font-medium">{account.name}</span>
        {open ? (
          <span className="block text-sm text-warning"><Money amount={open} currency={account.currency} /> to check</span>
        ) : seen && <span className="block text-sm text-muted-foreground">{shortDate(seen)}</span>}
      </span>
      <span className="grid justify-items-end">
        <Money amount={worthOf(account)} currency={account.currency} />
        {home && account.currency !== home && (
          <span className="text-sm text-muted-foreground">{wholeMoney(worthOf({ ...account, balance: account.home_balance }), home)}</span>
        )}
      </span>
    </Link>
  )
}

/** "What do I have?" */
export function Accounts() {
  const [adding, setAdding] = useState(false)
  const [showClosed, setShowClosed] = useState(false)
  const { data, error, refetch } = useAccounts()
  const { data: worth } = useWorth(12)
  if (error) return <Page title="Accounts"><Failed error={error} retry={refetch} /></Page>
  if (!data) return <Page title="Accounts"><Loading /></Page>
  const { accounts, totals, currency } = data
  const closed = accounts.filter((account) => account.closed)
  // Money on a closed account still counts, so it never hides.
  const empty = closed.filter(({ balance }) => Number(balance) === 0)
  const groups = ACCOUNT_GROUPS
    .map(({ name, kinds }) => ({ name, rows: accounts.filter((account) => !account.closed && kinds.includes(account.kind)) }))
    .concat({ name: 'Closed', rows: showClosed ? closed : closed.filter((account) => !empty.includes(account)) })
    .filter(({ rows }) => rows.length)
  return (
    <Page title="Accounts" action={<Button variant="outline" onClick={() => setAdding(true)}><Plus />Account</Button>}>
      {accounts.length ? (
        <Section title="Net worth">
          <Money amount={totals.net} currency={currency} whole size="figure" className="px-4" />
          <ValueLine name="Net worth" tall currency={currency} points={worth?.rows.map(({ date, net }) => ({ date, value: net })) ?? []} />
          <HaveOweBar own={totals.own} owe={totals.owe} currency={currency} />
        </Section>
      ) : (
        <Section>
          <Empty icon={Wallet} title="Add what you have and what you owe">
            <Button onClick={() => setAdding(true)}>Add an account</Button>
          </Empty>
        </Section>
      )}
      {groups.map(({ name, rows }) => (
        <Section key={name} title={name}>
          <div>{rows.map((account) => <AccountRow key={account.id} account={account} />)}</div>
        </Section>
      ))}
      {empty.length > 0 && !showClosed && (
        <Button variant="ghost" className="justify-self-start" onClick={() => setShowClosed(true)}>Show closed ({empty.length})</Button>
      )}
      <AddAccount home={currency} open={adding} close={() => setAdding(false)} />
    </Page>
  )
}
