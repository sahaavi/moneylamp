import { useQuery } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { useState } from 'react'
import { CategoryPicker } from '@/components/category-picker'
import { EntryForm } from '@/components/entry-form'
import { entryTitle } from '@/components/entry-row'
import { EventPick } from '@/components/event-pick'
import { Field, FormError } from '@/components/field'
import { Money } from '@/components/money'
import { SideSheet } from '@/components/side-sheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { call, get } from '@/lib/api'
import { changesOf, type EntryValues, valuesOf } from '@/lib/entry-values'
import { shortDate, shortTime } from '@/lib/format'
import { useAction, useEvents } from '@/lib/queries'
import { partOf, subject } from '@/lib/shared'
import type { Changed, Entry, HistoryStep } from '@/lib/types'
import { offerUndo, undoAction } from '@/lib/undo'

const DID = { add: 'Added', edit: 'Changed', delete: 'Deleted', undo: 'Undone' }

function Story({ entry }: { entry: Entry }) {
  const { data } = useQuery({
    queryKey: ['history', entry.id],
    queryFn: () => get<{ history: HistoryStep[] }>(`entries/${entry.id}/history`),
  })
  return (
    <div className="grid gap-1 border-t pt-4 text-sm text-muted-foreground">
      {entry.bank_text && <p>Bank text: {entry.bank_text}</p>}
      {entry.original && <p>Price: <Money {...entry.original} /></p>}
      {data?.history.map((step) => <p key={step.action}>{DID[step.kind]} by {step.by}, {shortTime(step.at)}</p>)}
    </div>
  )
}

type Props = { entry: Entry; close: () => void }

/** Someone else in the group added it. This person only says where it belongs for them. */
function OthersEntry({ entry, save, remove }: {
  entry: Entry
  save: { mutate: (values: EntryValues) => void; error: Error | null; isPending: boolean }
  remove: { mutate: () => void; isPending: boolean }
}) {
  const [values, setValues] = useState(() => valuesOf(entry))
  const change = (part: Partial<EntryValues>) => setValues((now) => ({ ...now, ...part }))
  const { data: events = [] } = useEvents()
  const { split } = entry
  if (!split) return null
  const part = partOf(entry)
  const trips = events.filter(({ name, hidden }) => !hidden || name === entry.event).map(({ name }) => name)
  const onOwnAccount = entry.kind === 'transfer' || split.paid_by === 'me'
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); save.mutate(values) }}>
      <div className="grid gap-1">
        <Money amount={part ?? entry.amount} currency={split.currency} size="figure" />
        <p className="text-muted-foreground">
          {part && <>your part of <Money amount={split.total} currency={split.currency} />, </>}
          {split.group}, {shortDate(entry.date)}
        </p>
        {part && <p className="text-muted-foreground">{subject(split.paid_by)} paid</p>}
      </div>
      {part && <CategoryPicker kind="expense" value={values.category} onPick={(category) => change({ category })} />}
      {part && trips.length > 0 && <EventPick value={values.event} names={trips} error={save.error} onPick={(event) => change({ event })} />}
      <Field label="Note" name="note" error={save.error}>
        {(parts) => <Input {...parts} maxLength={500} value={values.note} onChange={(event) => change({ note: event.target.value })} />}
      </Field>
      <FormError error={save.error} fields={['note', 'event']} />
      <Button type="submit" size="lg" disabled={save.isPending}>Save</Button>
      {onOwnAccount && (
        <Button type="button" variant="ghost" disabled={remove.isPending} onClick={() => remove.mutate()}>Not on {entry.kind === 'transfer' ? 'this account' : entry.account}</Button>
      )}
      <Story entry={entry} />
    </form>
  )
}

/** Everything about one entry, ready to change. */
export function EntrySheet({ entry, ...rest }: Omit<Props, 'entry'> & { entry: Entry | null }) {
  return (
    <SideSheet title={entry ? entryTitle(entry) : ''} open={entry !== null} onClose={rest.close}>
      {entry && <OpenEntry key={entry.id} entry={entry} {...rest} />}
    </SideSheet>
  )
}

function OpenEntry({ entry, close }: Props) {
  const save = useAction(
    (values: EntryValues) => call<Changed>('PATCH', `entries/${entry.id}`, changesOf(valuesOf(entry), values)),
    { quiet: true, done: ({ action }) => { offerUndo('Saved', undoAction(action)); close() } },
  )
  const remove = useAction(() => call<Changed>('DELETE', `entries/${entry.id}`), {
    done: ({ action }) => { offerUndo('Deleted', undoAction(action)); close() },
  })
  if (entry.split && entry.split.added_by !== 'me') return <OthersEntry entry={entry} save={save} remove={remove} />
  const deleteButton = (
    <Button type="button" variant="ghost" className="text-destructive" disabled={remove.isPending} onClick={() => remove.mutate()}>
      <Trash2 />Delete
    </Button>
  )
  if (entry.kind === 'opening' || entry.kind === 'correction') {
    return (
      <div className="grid gap-4 px-4 pb-6">
        <Money amount={entry.amount} currency={entry.currency} size="figure" />
        <p className="text-muted-foreground">{entry.account}, {shortDate(entry.date)}</p>
        {deleteButton}
        <Story entry={entry} />
      </div>
    )
  }
  return (
    <EntryForm start={valuesOf(entry)} recorded save={save.mutate} error={save.error} saving={save.isPending} label="Save">
      {deleteButton}
      <Story entry={entry} />
    </EntryForm>
  )
}
