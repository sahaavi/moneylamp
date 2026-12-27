import { useState } from 'react'
import { useNavigate } from 'react-router'
import { ConnectAgent } from '@/components/connect-agent'
import { StartFrame } from '@/components/start-frame'
import { Button } from '@/components/ui/button'

/** Step 3: the agent does the logging, so it is part of the set-up. */
export function StartAgent() {
  const go = useNavigate()
  const [connected, setConnected] = useState(false)
  return (
    <StartFrame title="Connect your AI agent" step={3}>
      <p className="text-sm text-muted-foreground">Then just tell it: “coffee 4.50” or “log this statement”.</p>
      <ConnectAgent onConnected={() => setConnected(true)} />
      <Button size="lg" variant={connected ? 'default' : 'ghost'} onClick={() => go('/')}>
        {connected ? 'Open Home' : 'Later'}
      </Button>
    </StartFrame>
  )
}
