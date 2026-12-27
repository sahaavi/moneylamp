import { expect, it } from 'vitest'
import { setupText } from './connect-agent'

const made = { url: 'http://localhost:8080/mcp', token: 'made-up' }

it.each(['Claude Code', 'Codex', 'Another agent'] as const)('%s gets the address and the token', (kind) => {
  expect(setupText(kind, made)).toContain(made.url)
  expect(setupText(kind, made)).toContain('Bearer made-up')
})
