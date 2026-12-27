import { Check, Copy } from 'lucide-react'
import { useRef, useState } from 'react'
import { Button } from '@/components/ui/button'

/** Something to paste elsewhere. It is shown once, so it is easy to take along. */
export function CopyBox({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  const box = useRef<HTMLPreElement>(null)
  async function copy() {
    // Browsers only allow copying on https and on this computer. Elsewhere, select the text.
    if (!navigator.clipboard) return box.current && window.getSelection()?.selectAllChildren(box.current)
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }
  return (
    <div className="grid gap-3 rounded-lg bg-muted p-3">
      <pre ref={box} className="max-h-32 overflow-auto text-xs whitespace-pre-wrap break-all">{text}</pre>
      <Button type="button" onClick={copy}>{copied ? <Check /> : <Copy />}{copied ? 'Copied' : 'Copy'}</Button>
    </div>
  )
}
