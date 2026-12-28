import { useQuery } from '@tanstack/react-query'
import { Check, LoaderCircle, Terminal } from 'lucide-react'
import { useState } from 'react'
import { CopyBox } from '@/components/copy-box'
import { withPassword } from '@/components/password-gate'
import { Button } from '@/components/ui/button'
import { call, get } from '@/lib/api'
import { useAction } from '@/lib/queries'
import type { Agent } from '@/lib/types'

type Connection = Agent & { token: string; url: string }

const KINDS = ['Claude Code', 'Codex', 'Another agent'] as const
type Kind = (typeof KINDS)[number]

/**
 * What to paste for each agent. The token is part of it, so it is shown only once.
 * An earlier connection goes first: both agents refuse a second one with the same name.
 */
export function setupText(kind: Kind, { url, token }: { url: string; token: string }) {
  if (kind === 'Claude Code') {
    return `claude mcp remove --scope user moneylamp; claude mcp add --scope user --transport http moneylamp ${url} --header "Authorization: Bearer ${token}"`
  }
  if (kind === 'Codex') {
    return `codex mcp remove moneylamp; mkdir -p ~/.codex && cat >> ~/.codex/config.toml <<'END'\n\n[mcp_servers.moneylamp]\nurl = "${url}"\nhttp_headers = { Authorization = "Bearer ${token}" }\nEND`
  }
  return `Address: ${url}\nHeader: Authorization: Bearer ${token}`
}

/** Pick an agent, paste one thing, and see it connect. */
export function ConnectAgent({ onConnected }: { onConnected?: () => void }) {
  const [kind, setKind] = useState<Kind>('Claude Code')
  const connect = useAction((picked: Kind) => {
    const name = picked === 'Another agent' ? 'My agent' : picked
    return withPassword(() => call<Connection>('POST', 'agents', { name }))
  }, { quiet: true })
  const made = connect.data
  const seen = useQuery({
    queryKey: ['agents', 'waiting', made?.id],
    enabled: made !== undefined,
    refetchInterval: ({ state }) => (state.data ? false : 2000),
    queryFn: async () => {
      const { agents } = await get<{ agents: Agent[] }>('agents')
      const used = Boolean(agents.find((agent) => agent.id === made?.id)?.last_used_at)
      if (used) onConnected?.()
      return used
    },
  })
  const goBack = useAction(() => call('DELETE', `agents/${made?.id}`), { done: () => connect.reset() })

  if (!made) {
    return (
      <div className="grid gap-2">
        <p className="mb-2 text-sm text-muted-foreground">
          Pick an agent that runs on your computer. The Claude and ChatGPT chat apps cannot reach Moneylamp.
        </p>
        {KINDS.map((name) => (
          <Button
            key={name} type="button" variant="outline" className="h-14 justify-start gap-3 text-base"
            disabled={connect.isPending} onClick={() => { setKind(name); connect.mutate(name) }}
          >
            <Terminal className="text-accent-foreground" />{name}
          </Button>
        ))}
        {connect.error && <p role="alert" className="text-sm text-destructive">{connect.error.message}</p>}
      </div>
    )
  }
  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">
        {kind === 'Another agent' ? 'Add an HTTP MCP server with these values.' : 'Paste this in a terminal, then open a new chat.'}
      </p>
      <CopyBox text={setupText(kind, made)} />
      {seen.data ? (
        <p role="status" className="flex items-center gap-2 font-medium text-good"><Check aria-hidden />Connected</p>
      ) : (
        <div className="flex items-center justify-between gap-3">
          <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
            <LoaderCircle aria-hidden className="size-4 animate-spin" />Waiting for {kind === 'Another agent' ? 'it' : kind}
          </p>
          <Button type="button" variant="ghost" size="sm" disabled={goBack.isPending} onClick={() => goBack.mutate()}>
            Pick another
          </Button>
        </div>
      )}
    </div>
  )
}
