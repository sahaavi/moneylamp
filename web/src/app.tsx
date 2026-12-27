import { QueryClientProvider } from '@tanstack/react-query'
import { type CSSProperties, useEffect } from 'react'
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router'
import { Toaster } from 'sonner'
import { CopyBox } from '@/components/copy-box'
import { Crash } from '@/components/crash'
import { PasswordGate } from '@/components/password-gate'
import { Shell } from '@/components/shell'
import { StartFrame } from '@/components/start-frame'
import { Failed } from '@/components/states'
import { Button } from '@/components/ui/button'
import { call } from '@/lib/api'
import { queryClient, useAction, useChecks, useMe } from '@/lib/queries'
import { AccountPage } from '@/pages/account'
import { Accounts } from '@/pages/accounts'
import { Activity } from '@/pages/activity'
import { BillsPage } from '@/pages/bills'
import { EventPage } from '@/pages/event'
import { Home } from '@/pages/home'
import { Insights } from '@/pages/insights'
import { PlanPage } from '@/pages/plan'
import { Agents } from '@/pages/settings-agents'
import { Categories } from '@/pages/settings-categories'
import { SignInSettings } from '@/pages/settings-sign-in'
import { Settings } from '@/pages/settings'
import { Shared } from '@/pages/shared'
import { SignIn } from '@/pages/sign-in'
import { StartAccounts } from '@/pages/start-accounts'
import { StartAgent } from '@/pages/start-agent'
import { StartYou } from '@/pages/start-you'
import { ToCheck } from '@/pages/to-check'

/** On a phone, a message must not cover the menu or the button to add. */
const ABOVE_THE_MENU = '9rem'
const MESSAGE = {
  '--normal-bg': 'var(--popover)',
  '--normal-text': 'var(--popover-foreground)',
  '--normal-border': 'var(--border)',
  '--border-radius': 'var(--radius-lg)',
  fontFamily: 'inherit',
} as CSSProperties

/** For new people and for those who are here already. The link has its secret after the #, which never reaches a server log. */
function Invited() {
  const go = useNavigate()
  const token = new URLSearchParams(window.location.hash.slice(1)).get('invite')
  const accept = useAction(() => call('POST', 'invites/accept', { token }), {
    quiet: true,
    done: () => go('/', { replace: true }),
  })
  const { mutate } = accept
  useEffect(() => mutate(), [mutate])
  return accept.error && (
    <StartFrame title="Your invite">
      <Failed error={accept.error} />
      <Button asChild variant="outline"><Link to="/" replace>Open Moneylamp</Link></Button>
    </StartFrame>
  )
}

function Pages() {
  const { data: me, error, refetch } = useMe()
  const { hash } = useLocation()
  if (error) return <StartFrame title="Moneylamp"><Failed error={error} retry={refetch} /></StartFrame>
  if (!me) return null
  if (hash.startsWith('#invite=')) return <Invited />
  if (me.needs_link) {
    return (
      <StartFrame title="Your first link">
        <p>It is in the log of your server:</p>
        <CopyBox text="docker compose logs app" />
      </StartFrame>
    )
  }
  if (!me.signed_in) {
    return (
      <Routes>
        {me.can_sign_up && <Route path="*" element={<StartYou me={me} />} />}
        <Route path={me.can_sign_up ? '/sign-in' : '*'} element={<SignIn />} />
      </Routes>
    )
  }
  if (!me.book) return <StartYou me={me} />
  return (
    <Routes>
      <Route path="/welcome/accounts" element={<StartAccounts currency={me.book.home_currency} />} />
      <Route path="/welcome/agent" element={<StartAgent />} />
      <Route path="*" element={<Inside />} />
    </Routes>
  )
}

function Inside() {
  const { data: me } = useMe()
  const { data: checks = [] } = useChecks()
  const { pathname } = useLocation()
  if (!me) return null
  return (
    <Shell me={me} waiting={checks.length}>
      <Crash key={pathname}><Routes>
        <Route path="/" element={<Home />} />
        <Route path="/activity" element={<Activity />} />
        <Route path="/activity/check" element={<ToCheck />} />
        <Route path="/insights" element={<Insights />} />
        <Route path="/insights/plan" element={<PlanPage />} />
        <Route path="/insights/bills" element={<BillsPage />} />
        <Route path="/insights/events/:id" element={<EventPage />} />
        <Route path="/accounts" element={<Accounts />} />
        <Route path="/accounts/:id" element={<AccountPage />} />
        <Route path="/shared/:id?" element={<Shared />} />
        <Route path="/settings" element={<Settings me={me} />} />
        <Route path="/settings/agents" element={<Agents />} />
        <Route path="/settings/categories" element={<Categories />} />
        <Route path="/settings/sign-in" element={<SignInSettings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes></Crash>
    </Shell>
  )
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Crash><BrowserRouter><Pages /></BrowserRouter></Crash>
      <PasswordGate />
      <Toaster position="bottom-center" mobileOffset={{ bottom: ABOVE_THE_MENU }} style={MESSAGE}
        toastOptions={{ actionButtonStyle: { background: 'var(--accent)', color: 'var(--accent-foreground)' } }} />
    </QueryClientProvider>
  )
}
