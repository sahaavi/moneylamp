import type { ReactNode } from 'react'
import { CategoryIcon } from '@/components/category-icon'
import { Money } from '@/components/money'
import { money } from '@/lib/format'
import { useHome } from '@/lib/queries'
import { paidTitle, partOf } from '@/lib/shared'
import type { Entry } from '@/lib/types'

export function entryTitle(entry: Entry) {
  if (entry.kind === 'transfer' && entry.split) return paidTitle(entry.split.paid_by, entry.split.shares[0]?.name ?? '')
  if (entry.kind === 'transfer' && !entry.merchant) return `${entry.account} to ${entry.to_account}`
  if (entry.kind === 'opening') return 'Starting balance'
  if (entry.kind === 'correction') return 'Balance updated'
  return entry.merchant || entry.bank_text || entry.category || 'No name'
}

function entryDetail(entry: Entry, part: boolean, home?: string) {
  const { split } = entry
  if (split && entry.kind === 'transfer') return split.group
  if (split) return [entry.category ?? 'No category', split.group, part && `of ${money(split.total, split.currency, home)}`].filter(Boolean).join(' · ')
  if (entry.kind === 'transfer') return entry.merchant ? `${entry.account} to ${entry.to_account}` : 'Transfer'
  if ((entry.lines?.length ?? 0) > 1) return `${entry.lines?.length} categories · ${entry.account}`
  const spending = entry.kind === 'expense' || entry.kind === 'refund'
  return [entry.category ?? (spending ? 'No category' : ''), entry.account].filter(Boolean).join(' · ')
}

/** One entry in a list, the same on every page. */
export function EntryRow({ entry, seenFrom, onOpen, extra }: {
  entry: Entry
  seenFrom?: string
  onOpen?: () => void
  extra?: ReactNode
}) {
  const home = useHome()
  const named = entry.category ?? entry.lines?.[0]?.category
  const balance = entry.kind === 'opening' || entry.kind === 'correction'
  const arrived = entry.kind === 'transfer' && entry.to_account === seenFrom
  // On the page of the account that paid, the whole amount is what left it.
  const part = seenFrom === entry.account ? undefined : partOf(entry)
  const way = arrived || entry.kind === 'income' || entry.kind === 'refund' ? 'in' : 'plain'
  const content = (
    <>
      <CategoryIcon name={balance ? 'balance' : named} transfer={entry.kind === 'transfer'} />
      <span className="min-w-0 grow">
        <span className="block truncate font-medium">{entryTitle(entry)}</span>
        <span className="block truncate text-sm text-muted-foreground">{entryDetail(entry, part !== undefined, home)}</span>
      </span>
      {extra}
      <Money amount={part ?? ((arrived && entry.to_amount) || entry.amount)}
        currency={part === undefined ? (arrived && entry.to_currency) || entry.currency : (entry.split?.currency ?? entry.currency)}
        way={way} />
    </>
  )
  const layout = 'flex w-full items-center gap-3 px-4 py-3 text-left'
  if (!onOpen) return <div className={layout}>{content}</div>
  return (
    <div
      role="button" tabIndex={0} onClick={onOpen}
      onKeyDown={(event) => {
        if (event.key !== 'Enter' && event.key !== ' ') return
        event.preventDefault()
        onOpen()
      }}
      className={`${layout} cursor-pointer rounded-lg outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring`}
    >
      {content}
    </div>
  )
}
