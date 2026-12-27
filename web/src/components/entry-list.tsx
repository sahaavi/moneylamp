import { List } from 'lucide-react'
import { useState } from 'react'
import { EntryRow } from '@/components/entry-row'
import { EntrySheet } from '@/components/entry-sheet'
import { Money } from '@/components/money'
import { Section } from '@/components/page'
import { Empty, Failed, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { dayTitle } from '@/lib/format'
import { type EntryFilters, useAccounts, useEntryPages } from '@/lib/queries'
import type { Entry } from '@/lib/types'

function byDay(entries: Entry[]) {
  const days = new Map<string, Entry[]>()
  for (const entry of entries) days.set(entry.date, [...(days.get(entry.date) ?? []), entry])
  return [...days]
}

/** Entries by day. A click opens one, ready to change. */
export function EntryList({ filters, empty = 'Nothing here', totals: withTotals, seenFrom }: {
  filters: EntryFilters
  empty?: string
  totals?: boolean
  /** The account whose page this is: money that arrived there shows as coming in. */
  seenFrom?: string
}) {
  const [open, setOpen] = useState<Entry | null>(null)
  const accounts = useAccounts()
  const list = useEntryPages(filters)
  if (list.error) return <Failed error={list.error} retry={list.refetch} />
  if (accounts.error) return <Failed error={accounts.error} retry={accounts.refetch} />
  if (list.isPending || accounts.isPending) return <Loading rows={6} />
  const home = accounts.data.currency
  const entries = list.data.pages.flatMap((page) => page.entries)
  const totals = list.data.pages[0]?.totals
  return (
    <Section>
      {withTotals && totals && entries.length > 0 && (
        <div className="flex justify-between border-b px-4 pb-3 text-sm">
          <span>In <Money amount={totals.income} currency={home} /></span>
          <span>Spent <Money amount={totals.spent} currency={home} /></span>
        </div>
      )}
      {!entries.length && <Empty icon={List} title={empty} />}
      {byDay(entries).map(([day, rows]) => (
        <section key={day}>
          <h2 className="px-4 pt-2 text-sm text-muted-foreground">{dayTitle(day)}</h2>
          {rows.map((entry) => (
            <EntryRow key={entry.id} entry={entry} seenFrom={seenFrom} onOpen={() => setOpen(entry)} />
          ))}
        </section>
      ))}
      {list.hasNextPage && (
        <Button variant="ghost" className="mx-4" disabled={list.isFetchingNextPage} onClick={() => list.fetchNextPage()}>
          Show more
        </Button>
      )}
      <EntrySheet entry={open} close={() => setOpen(null)} />
    </Section>
  )
}
