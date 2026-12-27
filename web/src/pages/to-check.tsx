import { CircleCheck } from 'lucide-react'
import { useState } from 'react'
import { ActivityTabs } from '@/components/activity-tabs'
import { CategoryIcon } from '@/components/category-icon'
import { EntryForm } from '@/components/entry-form'
import { EntryRow, entryTitle } from '@/components/entry-row'
import { Money } from '@/components/money'
import { Page, Section } from '@/components/page'
import { asChoices, Pick } from '@/components/pick'
import { SideSheet } from '@/components/side-sheet'
import { Empty, Failed, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { ownAccounts } from '@/lib/accounts'
import { call } from '@/lib/api'
import { type EntryValues, rowOf, valuesOfCheck } from '@/lib/entry-values'
import { shortDate } from '@/lib/format'
import { useAccounts, useAction, useChecks } from '@/lib/queries'
import type { Account, Check } from '@/lib/types'
import { offerUndo, undoAction } from '@/lib/undo'

type Answer = { ids: number[]; answer: 'record' | 'skip'; changes?: Record<string, unknown>; same?: number }

/** The buttons answer the question of the row. */
const WORDS: Partial<Record<Check['why'], { skip: string; record: string }>> = {
  duplicate: { skip: 'Same, skip it', record: 'Keep both' },
  other_side: { skip: 'Same, skip it', record: 'Keep both' },
}

function useAnswer(done?: () => void) {
  return useAction((answer: Answer) => call<{ recorded: number; action: number | null }>('POST', 'checks/answer', answer), {
    quiet: Boolean(done),
    done: ({ action }, { ids, answer }) => {
      if (action) offerUndo('Added', undoAction(action))
      if (answer === 'skip') offerUndo('Skipped', () => call('POST', 'checks/answer', { ids, answer: 'restore' }))
      done?.()
    },
  })
}

/** A move has two accounts, and the row itself knows only the other one. What Sam paid is on none. */
const accountsOf = ({ row, account }: Check) =>
  row.split && row.split.paid_by !== 'me' ? [`${row.split.paid_by} paid`] : [row.from_account, account, row.to_account]

function CheckCard({ check, group, onFix }: { check: Check; group?: string; onFix: () => void }) {
  const answer = useAnswer()
  const { row, why, ask, currency, match } = check
  const words = WORDS[why] ?? { skip: 'Skip', record: 'Add' }
  const send = (choice: Answer['answer']) => answer.mutate({ ids: [check.id], answer: choice })
  return (
    <Section>
      <div className="flex items-center gap-3 px-4">
        <CategoryIcon name={row.category} transfer={row.kind === 'transfer'} />
        <div className="min-w-0 grow">
          <p className="truncate font-medium">{row.merchant || row.description}</p>
          {/* Never cut off: this is what the person agrees to. */}
          <p className="text-sm break-words text-muted-foreground">
            {[
              row.category, group && `split with ${group}`, ...accountsOf(check), row.person && `with ${row.person}`, row.event,
              row.date && shortDate(row.date), row.note,
            ].filter(Boolean).join(' · ')}
          </p>
        </div>
        <Money amount={row.amount ?? '0'} currency={currency} way={row.kind === 'income' || row.kind === 'refund' ? 'in' : 'plain'} />
      </div>
      <p className="px-4 text-sm">
        {match && why === 'duplicate' ? `Is this the same as ${entryTitle(match)} on ${shortDate(match.date)}?` : ask}
      </p>
      <div className="flex items-center gap-2 px-4">
        <Button size="sm" disabled={answer.isPending} onClick={() => send('record')}>{words.record}</Button>
        <Button variant="outline" size="sm" disabled={answer.isPending} onClick={() => send('skip')}>{words.skip}</Button>
        <Button variant="ghost" size="sm" className="ml-auto" onClick={onFix}>Change</Button>
      </div>
    </Section>
  )
}

/** Someone in the group recorded that this person paid or was paid. Only they know where. */
function SharedCard({ check, accounts }: { check: Check; accounts: Account[] }) {
  const { id, row, ask, currency, match } = check
  const choices = ownAccounts(accounts).filter((account) => account.currency === currency).map(({ name }) => name)
  const [account, setAccount] = useState(choices[0] ?? '')
  const [another, setAnother] = useState(false)
  const answer = useAnswer()
  const send = (part: Partial<Answer>) => answer.mutate({ ids: [id], answer: 'record', ...part })
  return (
    <Section>
      <div className="flex items-center gap-3 px-4">
        <CategoryIcon transfer={row.kind === 'transfer'} name={row.kind === 'transfer' ? null : 'shared'} />
        <p className="min-w-0 grow">{ask}</p>
        {row.date && <span className="text-sm whitespace-nowrap text-muted-foreground">{shortDate(row.date)}</span>}
      </div>
      {match && !another ? (
        <>
          <div className="mx-4 rounded-lg border">
            <EntryRow entry={match} />
          </div>
          <div className="flex flex-wrap items-center gap-2 px-4">
            <span className="mr-2 text-sm">Is it this one?</span>
            <Button size="sm" disabled={answer.isPending} onClick={() => send({ same: match.id })}>Yes</Button>
            <Button size="sm" variant="outline" onClick={() => setAnother(true)}>No</Button>
          </div>
        </>
      ) : (
        <div className="flex items-center gap-2 px-4">
          {choices.length ? (
            <>
              <div className="w-48"><Pick aria-label="Account" value={account} choices={asChoices(choices)} onPick={setAccount} /></div>
              <Button disabled={answer.isPending} onClick={() => send({ changes: { account } })}>Add</Button>
            </>
          ) : <p className="text-sm text-muted-foreground">First, add an account in {currency}.</p>}
        </div>
      )}
    </Section>
  )
}

function Fix({ check, close }: { check: Check; close: () => void }) {
  const answer = useAnswer(close)
  const save = (values: EntryValues) =>
    answer.mutate({ ids: [check.id], answer: 'record', changes: rowOf(values, check.account ?? '') })
  return <EntryForm start={valuesOfCheck(check)} save={save} error={answer.error} saving={answer.isPending} label="Add" fixedAccount />
}

/** "Is what my agent sent right?" */
export function ToCheck() {
  const { data: checks, error, refetch } = useChecks()
  const accounts = useAccounts()
  const [fixing, setFixing] = useState<Check | null>(null)
  const all = useAnswer()
  const asked = checks?.filter(({ why }) => why === 'approve') ?? []
  return (
    <Page title="Activity" narrow action={asked.length > 1 && (
      <Button disabled={all.isPending} onClick={() => all.mutate({ ids: asked.map(({ id }) => id), answer: 'record' })}>
        Add all {asked.length}
      </Button>
    )}>
      <ActivityTabs />
      {error && <Failed error={error} retry={refetch} />}
      {(!checks || !accounts.data) && !error && <Loading />}
      {checks?.length === 0 && <Section><Empty icon={CircleCheck} title="All checked" /></Section>}
      {accounts.data && checks?.map((check) => (check.why === 'account' ? (
        <SharedCard key={check.id} check={check} accounts={accounts.data.accounts} />
      ) : (
        <CheckCard key={check.id} check={check} group={accounts.data.accounts.find(({ id }) => id === check.row.split?.group)?.name} onFix={() => setFixing(check)} />
      )))}
      <SideSheet title="Change and add" open={fixing !== null} onClose={() => setFixing(null)}>
        {fixing && <Fix key={fixing.id} check={fixing} close={() => setFixing(null)} />}
      </SideSheet>
    </Page>
  )
}
