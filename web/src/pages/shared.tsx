import { Users } from 'lucide-react'
import { useState } from 'react'
import { Link, Navigate, useParams } from 'react-router'
import { BalanceBars } from '@/components/charts/balance-bars'
import { CategoryIcon } from '@/components/category-icon'
import { EntrySheet } from '@/components/entry-sheet'
import { GroupSheet } from '@/components/group-sheet'
import { LinkTabs } from '@/components/link-tabs'
import { ROW } from '@/components/list-row'
import { Money } from '@/components/money'
import { Page, Section } from '@/components/page'
import { PersonBadge } from '@/components/person-badge'
import { SettleSheet } from '@/components/settle-sheet'
import { Empty, Failed, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { shortDate } from '@/lib/format'
import { useEntry, useGroup, useGroups } from '@/lib/queries'
import { seenBy } from '@/lib/shared'
import type { GroupPage, SharedEntry } from '@/lib/types'

const STEP = 20

function SharedRow({ group, entry, onOpen }: { group: GroupPage; entry: SharedEntry; onOpen: (id: number) => void }) {
  const { title, detail, asked } = seenBy(group, entry)
  const row = (
    <span className="flex w-full items-center gap-3 px-4 py-3 text-left">
      {entry.kind === 'transfer' ? <CategoryIcon transfer /> : <PersonBadge name={entry.paid_by} />}
      <span className="min-w-0 grow">
        <span className="block truncate font-medium">{title}</span>
        <span className="block truncate text-sm text-muted-foreground">{[detail, shortDate(entry.date)].filter(Boolean).join(' · ')}</span>
      </span>
      {asked && <span className="rounded-full bg-warning-soft px-2 py-0.5 text-xs font-medium whitespace-nowrap text-warning">To check</span>}
      <Money amount={entry.amount} currency={group.currency} way={entry.kind === 'refund' ? 'in' : 'plain'} />
    </span>
  )
  const own = entry.entry
  if (own !== null) return <Button variant="ghost" className={ROW} onClick={() => onOpen(own)}>{row}</Button>
  return asked ? <Link to="/activity/check" className={ROW}>{row}</Link> : row
}

function OneGroup({ id }: { id: number }) {
  const [limit, setLimit] = useState(STEP)
  const [sheet, setSheet] = useState<'people' | 'settle' | null>(null)
  const [open, setOpen] = useState<number | null>(null)
  const { data: group, error, refetch } = useGroup(id, limit)
  const { data: groups = [] } = useGroups()
  const { data: entry } = useEntry(open)
  if (error) return <Page title="Shared" narrow><Failed error={error} retry={refetch} /></Page>
  if (!group) return <Page title="Shared" narrow><Loading /></Page>
  const close = () => setSheet(null)
  const alone = group.people.length < 2
  return (
    <Page title={group.name} narrow action={
      <div className="flex gap-2">
        <Button variant="outline" onClick={() => setSheet('people')}>People</Button>
        {!alone && <Button onClick={() => setSheet('settle')}>Settle up</Button>}
      </div>
    }>
      {groups.length > 1 && <LinkTabs name="Groups" pages={groups.map(({ id: one, name }) => ({ to: `/shared/${one}`, name }))} />}
      <Section><BalanceBars people={group.people} currency={group.currency} /></Section>
      <Section title={group.entries.length ? 'Latest' : undefined}>
        {!group.entries.length && (
          <Empty icon={Users} title="Nothing shared yet">
            <p className="text-sm text-muted-foreground">Add an expense and choose “Split with”.</p>
          </Empty>
        )}
        <div>{group.entries.map((one) => <SharedRow key={one.id} group={group} entry={one} onOpen={setOpen} />)}</div>
        {group.count > group.entries.length && (
          <Button variant="ghost" className="mx-4" onClick={() => setLimit(limit + STEP)}>Show more</Button>
        )}
      </Section>
      <GroupSheet key={group.name} group={group} open={sheet === 'people'} close={close} />
      <SettleSheet group={group} open={sheet === 'settle'} close={close} />
      <EntrySheet entry={(open !== null && entry) || null} close={() => setOpen(null)} />
    </Page>
  )
}

/** "Who owes whom?" */
export function Shared() {
  const { id } = useParams()
  const { data: groups, error, refetch } = useGroups()
  if (error) return <Page title="Shared" narrow><Failed error={error} retry={refetch} /></Page>
  if (!groups) return <Page title="Shared" narrow><Loading /></Page>
  const chosen = groups.find((group) => group.id === Number(id))
  if (chosen) return <OneGroup key={chosen.id} id={chosen.id} />
  return <Navigate to={groups[0] ? `/shared/${groups[0].id}` : '/'} replace />
}
