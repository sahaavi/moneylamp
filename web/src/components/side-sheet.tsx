import { type ReactNode, useLayoutEffect, useRef } from 'react'
import { Sheet, SheetContent, SheetHeader, SheetTitle } from '@/components/ui/sheet'

/** The panel at the side: a full page on phones. */
export function SideSheet({ title, open, onClose, children }: {
  title: string
  open: boolean
  onClose: () => void
  children: ReactNode
}) {
  // The panel is opened by a row or a button that it does not know, so it remembers it to go back there.
  const opener = useRef<Element | null>(null)
  useLayoutEffect(() => {
    if (open) opener.current = document.activeElement
  }, [open])
  return (
    <Sheet open={open} onOpenChange={(shown) => !shown && onClose()}>
      <SheetContent aria-describedby={undefined} className="w-full gap-2 overflow-y-auto bg-card sm:max-w-md"
        onCloseAutoFocus={(event) => {
          event.preventDefault()
          if (opener.current instanceof HTMLElement) opener.current.focus()
        }}>
        <SheetHeader><SheetTitle className="text-xl">{title}</SheetTitle></SheetHeader>
        {children}
      </SheetContent>
    </Sheet>
  )
}
