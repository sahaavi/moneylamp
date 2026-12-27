import { ChartColumn, CircleUserRound, House, List, type LucideIcon, Users, Wallet } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, NavLink } from 'react-router'
import { toast } from 'sonner'
import { AddEntry } from '@/components/add-entry'
import { Logo } from '@/components/logo'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuRadioGroup,
  DropdownMenuRadioItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { auth } from '@/lib/api'
import { queryClient, useGroups } from '@/lib/queries'
import { type Theme, setTheme, useTheme } from '@/lib/theme'
import type { Me } from '@/lib/types'
import { cn } from '@/lib/utils'

const MENU: { to: string; name: string; icon: LucideIcon }[] = [
  { to: '/', name: 'Home', icon: House },
  { to: '/activity', name: 'Activity', icon: List },
  { to: '/insights', name: 'Insights', icon: ChartColumn },
  { to: '/accounts', name: 'Accounts', icon: Wallet },
]

async function signOut() {
  try {
    await auth('DELETE', 'auth/session')
  } catch (error) {
    if (error instanceof Error) toast.error(error.message)
    return
  }
  queryClient.clear()
  window.location.assign('/')
}

function PersonMenu({ me }: { me: Me }) {
  const theme = useTheme()
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" className="justify-start gap-3 px-3" aria-label="Your menu">
          <CircleUserRound className="size-5" />
          <span className="hidden truncate md:block">{me.book?.name}</span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuLabel className="truncate font-normal text-muted-foreground">{me.email}</DropdownMenuLabel>
        <DropdownMenuItem asChild><Link to="/settings">Settings</Link></DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuRadioGroup value={theme} onValueChange={(value) => setTheme(value as Theme)}>
          <DropdownMenuRadioItem value="light">Light</DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="dark">Dark</DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="system">Like this device</DropdownMenuRadioItem>
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={signOut}>Sign out</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

/** The same menu twice: a bar on the left on wide screens, a bar at the bottom on phones. */
function Menu({ waiting }: { waiting: number }) {
  const { data: groups = [] } = useGroups()
  const items = groups.length ? [...MENU, { to: '/shared', name: 'Shared', icon: Users }] : MENU
  return items.map(({ to, name, icon: Icon }) => (
    <NavLink
      key={to} to={to} end={to === '/'}
      className={({ isActive }) => cn(
        'relative flex flex-1 flex-col items-center gap-1 rounded-lg py-2 text-xs font-medium text-muted-foreground outline-none',
        'focus-visible:ring-2 focus-visible:ring-ring md:flex-none md:flex-row md:gap-3 md:px-3 md:text-sm md:hover:bg-muted',
        isActive && 'text-accent-foreground md:bg-accent md:hover:bg-accent',
      )}
    >
      <Icon aria-hidden className="size-5" />
      {name}
      {name === 'Activity' && waiting > 0 && (
        <span className="absolute top-1 left-1/2 ml-2 rounded-full bg-warning-soft px-1.5 text-xs text-warning md:static md:ml-auto">
          {waiting}<span className="sr-only"> to check</span>
        </span>
      )}
    </NavLink>
  ))
}

export function Shell({ me, waiting, children }: {
  me: Me
  waiting: number
  children: ReactNode
}) {
  return (
    <div className="md:grid md:grid-cols-[14rem_1fr]">
      <aside className="sticky top-0 hidden h-dvh flex-col gap-1 border-r bg-card p-4 md:flex">
        <div className="px-2 pt-2 pb-5"><Logo /></div>
        <nav aria-label="Main" className="grid gap-1"><Menu waiting={waiting} /></nav>
        <div className="mt-4 grid"><AddEntry /></div>
        <div className="mt-auto grid"><PersonMenu me={me} /></div>
      </aside>
      <div className="flex items-center justify-between px-4 pt-3 md:hidden">
        <Logo />
        <PersonMenu me={me} />
      </div>
      {children}
      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-40 flex border-t bg-card px-2 pb-safe md:hidden"
      >
        <Menu waiting={waiting} />
      </nav>
      <div className="fixed right-4 bottom-20 z-40 md:hidden"><AddEntry round /></div>
    </div>
  )
}
