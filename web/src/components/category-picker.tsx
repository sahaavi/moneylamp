import { Check } from 'lucide-react'
import { useState } from 'react'
import { categoryIcon } from '@/components/category-icon'
import { Button } from '@/components/ui/button'
import { isoDay } from '@/lib/format'
import { useCategories, useSummary } from '@/lib/queries'

const FIRST = 7

/** The categories this person uses most come first, the rest behind one button. */
export function CategoryPicker({ kind, value, onPick }: {
  kind: 'expense' | 'income'
  value: string | null
  onPick: (name: string) => void
}) {
  const [all, setAll] = useState(false)
  const { data: categories = [] } = useCategories()
  const of = kind === 'income' ? 'income' : 'spending'
  const { data: used } = useSummary({ period: isoDay().slice(0, 4), by: 'category', of, limit: 100 })
  const places = new Map(used?.rows.map((row, index) => [row.name, index]))
  const names = categories
    .filter((category) => category.kind === kind && (!category.hidden || category.name === value))
    .map((category) => category.name)
    .sort((a, b) => (places.get(a) ?? 99) - (places.get(b) ?? 99))
  const shown = all ? names : names.filter((name, index) => index < FIRST || name === value)
  return (
    <div role="group" aria-label="Category" className="flex flex-wrap gap-2">
      {shown.map((name) => {
        const Icon = name === value ? Check : categoryIcon(name)
        return (
          <Button
            key={name} type="button" size="sm" className="rounded-full" aria-pressed={name === value}
            variant={name === value ? 'default' : 'outline'} onClick={() => onPick(name)}
          >
            <Icon />{name}
          </Button>
        )
      })}
      {shown.length < names.length && (
        <Button type="button" size="sm" variant="ghost" className="rounded-full" onClick={() => setAll(true)}>More</Button>
      )}
    </div>
  )
}
