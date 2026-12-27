import { useState } from 'react'
import { Navigate, useParams } from 'react-router'
import { EditAccount, UpdateBalance } from '@/components/account-sheet'
import { GrowthBar } from '@/components/charts/two-part-bar'
import { ValueLine } from '@/components/charts'
import { EntryList } from '@/components/entry-list'
import { Money } from '@/components/money'
import { Page, Section } from '@/components/page'
import { Failed, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { shortDate } from '@/lib/format'
import { useAccounts, useBalances } from '@/lib/queries'

/** One account: its balance, how it moved, and its entries. */
export function AccountPage() {
  const id = Number(useParams().id)
  const [sheet, setSheet] = useState<'edit' | 'balance' | null>(null)
  const { data, error, refetch } = useAccounts()
  const { data: balances } = useBalances(id)
  if (error) return <Page title="Account" back="/accounts"><Failed error={error} retry={refetch} /></Page>
  if (!data) return <Page title="Account" back="/accounts"><Loading /></Page>
  const account = data.accounts.find((one) => one.id === id)
  if (!account) return <Navigate to="/accounts" replace />
  const shared = account.kind === 'group'
  if (shared && !account.closed) return <Navigate to={`/shared/${id}`} replace />
  const close = () => setSheet(null)
  const title = account.put_in ? 'Value' : account.owed ? 'You owe' : 'Balance'
  return (
    <Page title={account.name} back="/accounts" action={!shared && <Button variant="outline" onClick={() => setSheet('edit')}>Edit</Button>}>
      <Section title={account.closed ? 'Closed' : title}
        action={!account.closed && <Button variant="ghost" size="sm" className="-mr-3" onClick={() => setSheet('balance')}>Update</Button>}>
        <Money amount={account.balance} currency={account.currency} size="figure" className="px-4" />
        {account.valued_on && <p className="-mt-3 px-4 text-sm text-muted-foreground">Updated {shortDate(account.valued_on)}</p>}
        <ValueLine name={account.put_in ? 'Value' : account.owed ? 'You owed' : 'Balance'} tall daily currency={account.currency}
          points={balances?.rows.map(({ date, balance, put_in: putIn }) => ({ date, value: balance, putIn })) ?? []} />
        {account.put_in && <GrowthBar putIn={account.put_in} value={account.balance} currency={account.currency} />}
      </Section>
      <EntryList filters={{ account: account.name }} seenFrom={account.name} />
      <EditAccount key={account.name} account={account} open={sheet === 'edit'} close={close} />
      <UpdateBalance account={account} open={sheet === 'balance'} close={close} />
    </Page>
  )
}
