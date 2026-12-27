import { Plus, Wallet } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { EntryForm } from '@/components/entry-form'
import { SideSheet } from '@/components/side-sheet'
import { Empty } from '@/components/states'
import { Button } from '@/components/ui/button'
import { ownAccounts } from '@/lib/accounts'
import { call } from '@/lib/api'
import { bodyOf, emptyValues, type EntryValues } from '@/lib/entry-values'
import { useAccounts, useAction } from '@/lib/queries'
import { requestId } from '@/lib/request-id'
import type { Changed } from '@/lib/types'
import { offerUndo, undoAction } from '@/lib/undo'

const LAST = 'last-account'

function NewEntry({ close }: { close: () => void }) {
  const { data } = useAccounts()
  const [request] = useState(requestId)
  const add = useAction(
    (values: EntryValues) => call<Changed>('POST', 'entries', { ...bodyOf(values), request_id: request }),
    {
      quiet: true,
      done: ({ action }, { account }) => {
        localStorage.setItem(LAST, account)
        offerUndo('Added', undoAction(action))
        close()
      },
    },
  )
  if (!data) return null
  const open = ownAccounts(data.accounts)
  const first = open.find(({ name }) => name === localStorage.getItem(LAST)) ?? open[0]
  if (!first) {
    return (
      <Empty icon={Wallet} title="First, add an account">
        <Button asChild onClick={close}><Link to="/accounts">Accounts</Link></Button>
      </Empty>
    )
  }
  return <EntryForm start={emptyValues(first.name)} save={add.mutate} error={add.error} saving={add.isPending} label="Add" />
}

export function AddEntry({ round }: { round?: boolean }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button size={round ? 'icon' : 'lg'} aria-label="Add" onClick={() => setOpen(true)}
        className={round ? 'size-14 rounded-full shadow-lg' : undefined}>
        <Plus className="size-5" />{!round && 'Add'}
      </Button>
      <SideSheet title="Add" open={open} onClose={() => setOpen(false)}>
        <NewEntry close={() => setOpen(false)} />
      </SideSheet>
    </>
  )
}
