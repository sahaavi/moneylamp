import { Plus, X } from 'lucide-react'
import { useState } from 'react'
import { categoryIcon } from '@/components/category-icon'
import { Field, FormError } from '@/components/field'
import { ListRow } from '@/components/list-row'
import { Page, Section } from '@/components/page'
import { asChoices, Pick } from '@/components/pick'
import { SideSheet } from '@/components/side-sheet'
import { Failed, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { call } from '@/lib/api'
import { useAction, useCategories, useRules } from '@/lib/queries'
import type { Category } from '@/lib/types'
import { offerUndo } from '@/lib/undo'

const INCOME = 'Income'

function CategoryForm({ category, groups, close }: { category?: Category; groups: string[]; close: () => void }) {
  const [name, setName] = useState(category?.name ?? '')
  const [group, setGroup] = useState(category?.group ?? groups[0] ?? 'Other')
  const save = useAction(
    () => category ? call('PATCH', `categories/${category.id}`, { name, group })
      : call('POST', 'categories', { name, group, kind: group === INCOME ? 'income' : 'expense' }),
    { quiet: true, done: close },
  )
  const hide = useAction(() => call('PATCH', `categories/${category?.id}`, { hidden: !category?.hidden }), { done: close })
  return (
    <form className="grid gap-4 px-4 pb-6" onSubmit={(event) => { event.preventDefault(); save.mutate() }}>
      <Field label="Name" name="name" error={save.error}>
        {(parts) => <Input {...parts} required autoFocus={!category} maxLength={60} value={name} onChange={(event) => setName(event.target.value)} />}
      </Field>
      {category?.kind !== 'income' && (
        <Field label="Group" name="group" error={save.error}>
          {(parts) => <Pick {...parts} value={group} choices={asChoices(category ? groups.filter((one) => one !== INCOME) : groups)} onPick={setGroup} />}
        </Field>
      )}
      <FormError error={save.error} fields={['name', 'group']} />
      <Button type="submit" size="lg" disabled={save.isPending}>Save</Button>
      {category && <Button type="button" variant="ghost" onClick={() => hide.mutate()}>{category.hidden ? 'Use it again' : 'Stop using it'}</Button>}
    </form>
  )
}

function Remembered() {
  const { data: rules = [] } = useRules()
  const remove = useAction((rule: (typeof rules)[number]) => call('DELETE', `rules/${rule.id}`), {
    done: (_, { when, category }) => offerUndo('Forgotten', () => call('POST', 'rules', { when, category })),
  })
  if (!rules.length) return null
  return (
    <Section title="Remembered shops">
      <div>
        {rules.map((rule) => (
          <ListRow key={rule.id} name={rule.when} detail={rule.category}>
            <Button variant="ghost" size="icon" aria-label={`Forget ${rule.when}`} onClick={() => remove.mutate(rule)}><X /></Button>
          </ListRow>
        ))}
      </div>
    </Section>
  )
}

export function Categories() {
  const [open, setOpen] = useState<Category | 'new' | null>(null)
  const { data: categories, error, refetch } = useCategories()
  if (error) return <Page title="Categories" back="/settings" narrow><Failed error={error} retry={refetch} /></Page>
  if (!categories) return <Page title="Categories" back="/settings" narrow><Loading /></Page>
  const groups = [...new Set(categories.map(({ group }) => group))]
  const close = () => setOpen(null)
  return (
    <Page title="Categories" back="/settings" narrow action={<Button variant="outline" onClick={() => setOpen('new')}><Plus />Category</Button>}>
      <Section>
        {groups.map((group) => (
          <div key={group} className="grid gap-2 px-4 py-1">
            <h2 className="text-sm text-muted-foreground">{group}</h2>
            <div className="flex flex-wrap gap-2">
              {categories.filter((category) => category.group === group).map((category) => {
                const Icon = categoryIcon(category.name)
                return (
                  <Button key={category.id} variant="outline" className="rounded-full" onClick={() => setOpen(category)}>
                    <Icon />{category.hidden ? <s className="text-muted-foreground">{category.name}<span className="sr-only">, not used</span></s> : category.name}
                  </Button>
                )
              })}
            </div>
          </div>
        ))}
      </Section>
      <Remembered />
      <SideSheet title={open === 'new' ? 'New category' : (open?.name ?? '')} open={open !== null} onClose={close}>
        {open && <CategoryForm category={open === 'new' ? undefined : open} groups={groups} close={close} />}
      </SideSheet>
    </Page>
  )
}
