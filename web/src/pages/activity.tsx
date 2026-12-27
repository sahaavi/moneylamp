import { Search, X } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import { useSearchParams } from 'react-router'
import { ActivityTabs } from '@/components/activity-tabs'
import { EntryList } from '@/components/entry-list'
import { MonthSwitcher } from '@/components/month-switcher'
import { Page } from '@/components/page'
import { asChoices, Pick } from '@/components/pick'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { daysIn, isoDay } from '@/lib/format'
import { NONE } from '@/lib/links'
import { useAccounts, useCategories } from '@/lib/queries'

const ALL = 'all'

/** "What happened?" The address holds the filters, so Home and Insights can link to a filtered list. */
export function Activity() {
  const [params, setParams] = useSearchParams()
  const [text, setText] = useState(params.get('text') ?? '')
  const search = useDeferredValue(text.trim())
  const { data: accounts } = useAccounts()
  const { data: categories = [] } = useCategories()
  const month = params.get('month') ?? isoDay().slice(0, 7)
  const account = params.get('account') ?? ''
  const category = params.get('category') ?? ''
  const set = (name: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value === ALL) next.delete(name)
    else next.set(name, value)
    setParams(next, { replace: true })
  }
  const shop = params.get('shop') ?? ''
  const event = params.get('event') ?? ''
  // A search, a trip and a bill look through everything, not only this month.
  const everything = Boolean(search || event || (shop && !params.has('month')))
  const range = everything ? {} : { since: `${month}-01`, until: `${month}-${daysIn(month)}` }

  return (
    <Page title="Activity" action={!everything && <MonthSwitcher month={month} onChange={(next) => set('month', next)} />}>
      <ActivityTabs />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-[2fr_1fr_1fr]">
        <div className="relative col-span-2 md:col-span-1">
          <Search aria-hidden className="absolute inset-y-0 left-3 my-auto size-4 text-muted-foreground" />
          <Input type="search" aria-label="Search" placeholder="Search" className="bg-card pl-9" value={text}
            onChange={(event) => setText(event.target.value)} />
        </div>
        <Pick aria-label="Account" className="w-full bg-card" value={account || ALL} onPick={(name) => set('account', name)}
          choices={[{ value: ALL, name: 'All accounts' }, ...asChoices(accounts?.accounts.map(({ name }) => name) ?? [])]} />
        <Pick aria-label="Category" className="w-full bg-card" value={category || ALL} onPick={(name) => set('category', name)}
          choices={[{ value: ALL, name: 'All categories' }, { value: NONE, name: 'No category' }, ...asChoices(categories.map(({ name }) => name))]} />
      </div>
      {[['shop', shop], ['event', event]].map(([name = '', value]) => value && (
        <Button key={name} variant="secondary" size="sm" className="justify-self-start rounded-full" aria-label={`Show all, not only ${value}`}
          onClick={() => set(name, ALL)}>{value === NONE ? 'No name' : value}<X /></Button>
      ))}
      <EntryList filters={{ text: search, account, category, shop, event, ...range }} totals empty={search ? 'Nothing found' : 'Nothing here'} />
    </Page>
  )
}
