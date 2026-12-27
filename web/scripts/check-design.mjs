// Keeps every page consistent: pages may only use shared parts, named colours and five text sizes.
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

const rules = [
  [/<(button|input|select|textarea)[\s>]/, 'Use the part from components/ui'],
  [/#[0-9a-fA-F]{6}\b|\brgba?\(|\boklch\(/, 'Use a colour name from index.css'],
  [/\b(?:bg|text|border|fill|stroke)-(?:red|green|blue|gray|slate|zinc|neutral|emerald|amber|yellow|purple|orange|white|black)\b/, 'Use a colour name from index.css'],
  [/\btext-(?:lg|2xl|4xl|5xl|6xl|\[)/, 'Text sizes: xs, sm, base, xl, 3xl'],
  [/\bfont-(?:bold|light|thin|black|extrabold)\b/, 'Weights: normal, medium, semibold'],
  [/\b(?:p|m|gap|w|h)[xytblr]?-\[/, 'Use a size from the scale'],
  [/toFixed\(|toLocaleString\(/, 'Use lib/format'],
]

const files = readdirSync('src', { recursive: true })
  .filter((name) => name.endsWith('.tsx') && !name.includes('.test.') && !name.startsWith(join('components', 'ui')))

let found = 0
for (const name of files) {
  readFileSync(join('src', name), 'utf8').split('\n').forEach((line, index) => {
    for (const [pattern, advice] of rules) {
      if (pattern.test(line)) {
        console.error(`src/${name}:${index + 1}  ${advice}\n    ${line.trim()}`)
        found += 1
      }
    }
  })
}
process.exit(found ? 1 : 0)
