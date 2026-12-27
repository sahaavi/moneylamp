import { Check } from 'lucide-react'
import { Field } from '@/components/field'
import { MoneyInput } from '@/components/money-input'
import { Pick } from '@/components/pick'
import { Button } from '@/components/ui/button'
import type { SplitValues } from '@/lib/entry-values'
import { NONE } from '@/lib/links'
import { subject } from '@/lib/shared'
import type { Group } from '@/lib/types'

const namesIn = (group?: Group) => group?.people.map(({ name, me }) => (me ? 'me' : name)) ?? []

/** "Split with Flat, paid by Sam": equal between everyone, until the person says otherwise. */
export function SplitWith({ split, groups, onlyMe, error, onChange }: {
  split: SplitValues | null
  groups: Group[]
  /** It is on an account of this person, so nobody else can have paid. */
  onlyMe?: boolean
  error: Error | null
  onChange: (split: SplitValues | null) => void
}) {
  const group = groups.find(({ id }) => id === split?.group)
  const names = [...new Set([...namesIn(group), ...(split?.people ?? [])])]
  const pick = (id: string) => {
    const next = groups.find((one) => String(one.id) === id)
    onChange(next ? { group: next.id, paid_by: 'me', people: namesIn(next), amounts: null } : null)
  }
  return (
    <div className="grid gap-3">
      <div className="grid grid-cols-2 gap-3">
        <Field label="Split with" name="split" error={error}>
          {(parts) => (
            <Pick {...parts} value={split ? String(split.group) : NONE} onPick={pick}
              choices={[{ value: NONE, name: 'Nobody' }, ...groups.map(({ id, name }) => ({ value: String(id), name }))]} />
          )}
        </Field>
        {split && !onlyMe && (
          <Field label="Paid by" name="paid_by" error={error}>
            {(parts) => (
              <Pick {...parts} value={split.paid_by} choices={names.map((name) => ({ value: name, name: subject(name) }))}
                onPick={(paid_by) => onChange({ ...split, paid_by })} />
            )}
          </Field>
        )}
      </div>
      {split && !split.amounts && (
        <div role="group" aria-label="Who shares it" className="flex flex-wrap items-center gap-2">
          {names.map((name) => {
            const on = split.people.includes(name)
            return (
              <Button key={name} type="button" size="sm" variant={on ? 'secondary' : 'outline'} aria-pressed={on} className="rounded-full"
                onClick={() => onChange({ ...split, people: names.filter((one) => (one === name ? !on : split.people.includes(one))) })}>
                {on && <Check />}{subject(name)}
              </Button>
            )
          })}
          <Button type="button" variant="ghost" size="sm" onClick={() => onChange({ ...split, amounts: Object.fromEntries(names.map((name) => [name, ''])) })}>
            Not equal
          </Button>
        </div>
      )}
      {split?.amounts && (
        <div className="grid gap-2">
          {names.map((name) => (
            <div key={name} className="flex items-center justify-between gap-3">
              <span className="truncate">{subject(name)}</span>
              <div className="w-36 shrink-0">
                <MoneyInput aria-label={`Part of ${subject(name)}`} currency={group?.currency ?? ''} value={split.amounts?.[name] ?? ''}
                  onChange={(event) => onChange({ ...split, amounts: { ...split.amounts, [name]: event.target.value } })} />
              </div>
            </div>
          ))}
          <Button type="button" variant="ghost" size="sm" className="justify-self-start" onClick={() => onChange({ ...split, people: names, amounts: null })}>Equal</Button>
        </div>
      )}
    </div>
  )
}
