import { Plus, X } from 'lucide-react'
import { MoneyInput } from '@/components/money-input'
import { asChoices, Pick } from '@/components/pick'
import { Button } from '@/components/ui/button'
import type { SplitLine } from '@/lib/types'

/** One receipt over several categories. The app checks that the parts add up. */
export function SplitLines({ lines, onChange, names, currency }: {
  lines: SplitLine[]
  onChange: (lines: SplitLine[]) => void
  names: string[]
  currency: string
}) {
  const change = (at: number, part: Partial<SplitLine>) =>
    onChange(lines.map((line, index) => (index === at ? { ...line, ...part } : line)))
  return (
    <div className="grid gap-2">
      {lines.map((line, index) => (
        <div key={index} className="flex items-center gap-2">
          <Pick aria-label={`Category ${index + 1}`} value={line.category ?? ''} placeholder="Category" choices={asChoices(line.category && !names.includes(line.category) ? [line.category, ...names] : names)}
            onPick={(category) => change(index, { category })} />
          <div className="w-36 shrink-0">
            <MoneyInput aria-label={`Amount ${index + 1}`} currency={currency} value={line.amount}
              onChange={(event) => change(index, { amount: event.target.value })} />
          </div>
          <Button type="button" variant="ghost" size="icon-sm" aria-label={`Remove part ${index + 1}`}
            onClick={() => onChange(lines.filter((_, at) => at !== index))}><X /></Button>
        </div>
      ))}
      <Button type="button" variant="ghost" size="sm" className="justify-self-start"
        onClick={() => onChange([...lines, { category: null, amount: '' }])}><Plus />Another part</Button>
    </div>
  )
}
