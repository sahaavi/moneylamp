import { Plus } from 'lucide-react'
import { useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { MoneyInput } from '@/components/money-input'
import { StartFrame } from '@/components/start-frame'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { ACCOUNT_KINDS, accountKind } from '@/lib/accounts'
import { ApiError, call } from '@/lib/api'
import { useAction } from '@/lib/queries'
import type { AccountKind } from '@/lib/types'

type Row = { id: number; kind: AccountKind; name: string; balance: string }

const newRow = (id: number, kind: AccountKind): Row => ({ id, kind, name: accountKind(kind).name, balance: '' })

/** Step 2: today's balances. Net worth is right from the first minute. */
export function StartAccounts({ currency }: { currency: string }) {
  const go = useNavigate()
  const [rows, setRows] = useState([newRow(0, 'chequing'), newRow(1, 'card'), newRow(2, 'savings')])
  const [wrong, setWrong] = useState<{ row: number; field: string }>()
  const saved = useRef(new Set<number>())
  const filled = rows.filter((row) => row.balance.trim() !== '')
  const change = (id: number, part: Partial<Row>) =>
    setRows(rows.map((row) => (row.id === id ? { ...row, ...part } : row)))

  const save = useAction(async () => {
    setWrong(undefined)
    for (const { id, kind, name, balance } of filled) {
      if (saved.current.has(id)) continue
      try {
        await call('POST', 'accounts', { kind, name, balance })
        saved.current.add(id)
      } catch (error) {
        if (error instanceof ApiError) setWrong({ row: id, field: error.field })
        throw error
      }
    }
  }, { quiet: true, done: () => go('/welcome/agent') })

  return (
    <StartFrame title="What do you have today?" step={2}>
      <form className="grid gap-4" onSubmit={(event) => { event.preventDefault(); save.mutate() }}>
        <p className="text-sm text-muted-foreground">What you record for today still changes these balances.</p>
        {rows.map(({ id, kind, name, balance }) => {
          const { icon: Icon, owed } = accountKind(kind)
          return (
            <div key={id} className="flex items-center gap-2">
              <Icon aria-hidden className="size-5 shrink-0 text-accent-foreground" />
              <Input aria-label="Name" value={name} required maxLength={80} disabled={saved.current.has(id)}
                aria-invalid={wrong?.row === id && wrong.field === 'name' ? true : undefined}
                onChange={(event) => change(id, { name: event.target.value })} />
              <div className="w-40 shrink-0">
                <MoneyInput
                  aria-label={owed ? `You owe on ${name}` : `Balance of ${name}`} currency={currency}
                  placeholder={owed ? 'You owe' : 'Balance'} value={balance} disabled={saved.current.has(id)}
                  aria-invalid={wrong?.row === id && wrong.field !== 'name' ? true : undefined}
                  onChange={(event) => change(id, { balance: event.target.value })}
                />
              </div>
            </div>
          )
        })}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button type="button" variant="ghost" className="justify-self-start"><Plus />Another account</Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start">
            {ACCOUNT_KINDS.map(({ kind, name }) => (
              <DropdownMenuItem key={kind} onSelect={() => setRows([...rows, newRow(rows.length, kind)])}>
                {name}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
        {save.error && <p role="alert" className="text-sm text-destructive">{save.error.message}</p>}
        <Button type="submit" size="lg" disabled={save.isPending}>{filled.length ? 'Continue' : 'Skip'}</Button>
      </form>
    </StartFrame>
  )
}
