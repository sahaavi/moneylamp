import { useLocation } from 'react-router'
import { LinkTabs } from '@/components/link-tabs'
import { useChecks } from '@/lib/queries'

export function ActivityTabs() {
  const { data: checks = [] } = useChecks()
  const { pathname } = useLocation()
  if (!checks.length && pathname === '/activity') return null
  return (
    <LinkTabs name="Activity" pages={[{ to: '/activity', name: 'All' }, { to: '/activity/check', name: `To check (${checks.length})` }]} />
  )
}
