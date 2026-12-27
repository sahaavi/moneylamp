import { NavLink } from 'react-router'
import { cn } from '@/lib/utils'

/** Looks like tabs, but each one is a page of its own, so "back" and links work. */
export function LinkTabs({ name, pages }: { name: string; pages: { to: string; name: string }[] }) {
  return (
    <nav aria-label={name} className="flex w-fit gap-1 rounded-lg bg-muted p-1">
      {pages.map((page) => (
        <NavLink key={page.to} to={page.to} end className={({ isActive }) => cn(
          'rounded-md px-3 py-1 text-sm font-medium text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring',
          isActive && 'bg-card text-foreground shadow-sm',
        )}>
          {page.name}
        </NavLink>
      ))}
    </nav>
  )
}

export function InsightTabs({ month }: { month: string }) {
  const at = `?month=${month}`
  return (
    <LinkTabs name="Insights" pages={[
      { to: `/insights${at}`, name: 'Spending' }, { to: `/insights/plan${at}`, name: 'Plan' }, { to: `/insights/bills${at}`, name: 'Bills' },
    ]} />
  )
}
