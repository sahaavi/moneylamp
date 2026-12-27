import { Bot, Plus } from 'lucide-react'
import { useState } from 'react'
import { useLocation } from 'react-router'
import { ConnectAgent } from '@/components/connect-agent'
import { Field, FormError } from '@/components/field'
import { ListRow, ROW } from '@/components/list-row'
import { Page, Section } from '@/components/page'
import { withPassword } from '@/components/password-gate'
import { SideSheet } from '@/components/side-sheet'
import { Empty, Failed, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { call } from '@/lib/api'
import { ago } from '@/lib/format'
import { useAction, useAgents } from '@/lib/queries'
import type { Agent } from '@/lib/types'

const MODES: { mode: Agent['mode']; name: string; about: string }[] = [
  { mode: 'record', name: 'Record and show me', about: 'Clear entries at once, doubts go to To check' },
  { mode: 'ask', name: 'Ask me first', about: 'Everything goes to To check' },
  { mode: 'read', name: 'Read only', about: 'Answers questions, changes nothing' },
]

function EditAgent({ agent, close }: { agent: Agent; close: () => void }) {
  const [name, setName] = useState(agent.name)
  const [mode, setMode] = useState(agent.mode)
  const save = useAction(() => withPassword(() => call('PATCH', `agents/${agent.id}`, { name, mode })), { quiet: true, done: close })
  const remove = useAction(() => call('DELETE', `agents/${agent.id}`), { done: close })
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); save.mutate() }}>
      <Field label="Name" name="name" error={save.error}>
        {(parts) => <Input {...parts} required maxLength={40} value={name} onChange={(event) => setName(event.target.value)} />}
      </Field>
      <div role="group" aria-label="What it may do" className="grid gap-2">
        {MODES.map((choice) => (
          <Button key={choice.mode} type="button" aria-pressed={mode === choice.mode} variant={mode === choice.mode ? 'secondary' : 'outline'}
            className="grid h-auto justify-items-start gap-0.5 px-4 py-3 text-left whitespace-normal" onClick={() => setMode(choice.mode)}>
            <span className="text-base">{choice.name}</span>
            <span className="font-normal text-muted-foreground">{choice.about}</span>
          </Button>
        ))}
      </div>
      <FormError error={save.error} fields={['name']} />
      <Button type="submit" size="lg" disabled={save.isPending}>Save</Button>
      <Button type="button" variant="ghost" className="text-destructive" disabled={remove.isPending} onClick={() => remove.mutate()}>Disconnect</Button>
    </form>
  )
}

/** A link with this at the end opens the choice of agents at once. */
const CONNECT = '#connect'

export function Agents() {
  const [open, setOpen] = useState<Agent | null>(null)
  const { hash } = useLocation()
  const [adding, setAdding] = useState(hash === CONNECT)
  const { data: agents, error, refetch } = useAgents()
  return (
    <Page title="AI agents" back="/settings" narrow
      action={Boolean(agents?.length) && <Button variant="outline" onClick={() => setAdding(true)}><Plus />Agent</Button>}>
      {error && <Failed error={error} retry={refetch} />}
      {!agents && !error && <Loading rows={2} />}
      {agents && agents.length > 0 && (
        <Section>
          <div>
            {agents.map((agent) => (
              <Button key={agent.id} variant="ghost" className={ROW} onClick={() => setOpen(agent)}>
                <ListRow icon={Bot} name={agent.name} go
                  detail={`${MODES.find(({ mode }) => mode === agent.mode)?.name} · ${agent.last_used_at ? `used ${ago(agent.last_used_at)}` : 'not used yet'}`} />
              </Button>
            ))}
          </div>
        </Section>
      )}
      {agents?.length === 0 && (
        <Section>
          <Empty icon={Bot} title="Let your own agent do the logging">
            <Button onClick={() => setAdding(true)}>Connect an agent</Button>
          </Empty>
        </Section>
      )}
      <Section title="Things to say">
        <ul className="grid gap-2 px-4 text-muted-foreground">
          <li>“Log this statement on my Visa”</li>
          <li>“Lunch 18.75, paid cash”</li>
          <li>“What did I spend on food in November?”</li>
          <li>“Make a plan from my last three months”</li>
        </ul>
      </Section>
      <SideSheet title={open?.name ?? ''} open={open !== null} onClose={() => setOpen(null)}>
        {open && <EditAgent agent={open} close={() => setOpen(null)} />}
      </SideSheet>
      <SideSheet title="Connect an agent" open={adding} onClose={() => setAdding(false)}>
        <div className="px-4 pb-6"><ConnectAgent /></div>
      </SideSheet>
    </Page>
  )
}
