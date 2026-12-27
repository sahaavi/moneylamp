import { Plus, X } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { CopyBox } from '@/components/copy-box'
import { Field, FormError } from '@/components/field'
import { ListRow } from '@/components/list-row'
import { withPassword } from '@/components/password-gate'
import { SideSheet } from '@/components/side-sheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { call } from '@/lib/api'
import { useAction } from '@/lib/queries'
import type { Group } from '@/lib/types'

function NewGroup({ close }: { close: () => void }) {
  const go = useNavigate()
  const [name, setName] = useState('')
  const [people, setPeople] = useState([''])
  const start = useAction(
    () => call<Group>('POST', 'groups', { name, people: people.map((one) => one.trim()).filter(Boolean) }),
    { quiet: true, done: ({ id }) => { close(); go(`/shared/${id}`) } },
  )
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); start.mutate() }}>
      <Field label="Name" name="name" error={start.error}>
        {(parts) => <Input {...parts} required autoFocus maxLength={60} placeholder="Flat" value={name} onChange={(event) => setName(event.target.value)} />}
      </Field>
      {people.map((person, index) => (
        <Field key={index} label={index ? 'And' : 'With'}>
          {(parts) => (
            <Input {...parts} required={!index} maxLength={60} placeholder="First name" value={person}
              onChange={(event) => setPeople(people.map((one, at) => (at === index ? event.target.value : one)))} />
          )}
        </Field>
      ))}
      <Button type="button" variant="ghost" size="sm" className="justify-self-start" onClick={() => setPeople([...people, ''])}><Plus />Person</Button>
      <FormError error={start.error} fields={['name']} />
      <Button type="submit" size="lg" disabled={start.isPending}>Start</Button>
    </form>
  )
}

export function StartGroup({ open, close }: { open: boolean; close: () => void }) {
  return <SideSheet title="Start a group" open={open} onClose={close}><NewGroup close={close} /></SideSheet>
}

function Person({ group, person }: { group: Group; person: Group['people'][number] }) {
  const path = `groups/${group.id}/people/${person.id}`
  const invite = useAction(() => withPassword(() => call<{ link: string }>('POST', `${path}/invite`)))
  const remove = useAction(() => call('DELETE', path))
  const link = invite.data?.link
  return (
    <li>
      <ListRow initial={person.name} name={person.me ? 'You' : person.name} detail={person.joined ? undefined : 'Not in the app'}>
        {!person.joined && !link && <Button size="sm" variant="outline" disabled={invite.isPending} onClick={() => invite.mutate()}>Invite</Button>}
        {!person.me && (
          <Button size="icon-sm" variant="ghost" aria-label={`Remove ${person.name}`} disabled={remove.isPending} onClick={() => remove.mutate()}><X /></Button>
        )}
      </ListRow>
      {link && (
        <div className="grid gap-2 px-4 pb-3">
          <p className="text-sm text-muted-foreground">Send this to {person.name}. It works once, for 7 days.</p>
          <CopyBox text={link} />
        </div>
      )}
    </li>
  )
}

function EditGroup({ group, close }: { group: Group; close: () => void }) {
  const go = useNavigate()
  const [name, setName] = useState(group.name)
  const [person, setPerson] = useState('')
  const rename = useAction(() => call('PATCH', `groups/${group.id}`, { name }), { quiet: true, done: close })
  const add = useAction(() => call('POST', `groups/${group.id}/people`, { name: person }), { quiet: true, done: () => setPerson('') })
  const me = group.people.find((one) => one.me)
  const leave = useAction(() => call('DELETE', `groups/${group.id}/people/${me?.id}`), { done: () => go('/') })
  return (
    <div className="grid gap-4 pb-6">
      <ul>{group.people.map((one) => <Person key={one.id} group={group} person={one} />)}</ul>
      <form className="flex items-end gap-2 px-4" onSubmit={(event) => { event.preventDefault(); add.mutate() }}>
        <div className="grow">
          <Field label="Add a person" name="name" error={add.error}>
            {(parts) => <Input {...parts} required maxLength={60} placeholder="First name" value={person} onChange={(event) => setPerson(event.target.value)} />}
          </Field>
        </div>
        <Button type="submit" variant="outline" disabled={add.isPending}>Add</Button>
      </form>
      <form className="flex items-end gap-2 px-4" onSubmit={(event) => { event.preventDefault(); rename.mutate() }}>
        <div className="grow">
          <Field label="Name of the group" name="name" error={rename.error}>
            {(parts) => <Input {...parts} required maxLength={60} value={name} onChange={(event) => setName(event.target.value)} />}
          </Field>
        </div>
        <Button type="submit" variant="outline" disabled={rename.isPending || name === group.name}>Save</Button>
      </form>
      <Button variant="ghost" className="mx-4" disabled={leave.isPending} onClick={() => leave.mutate()}>Leave this group</Button>
    </div>
  )
}

export function GroupSheet({ group, open, close }: { group: Group; open: boolean; close: () => void }) {
  return <SideSheet title="People" open={open} onClose={close}><EditGroup group={group} close={close} /></SideSheet>
}
