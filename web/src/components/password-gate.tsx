import { useEffect, useState } from 'react'
import { Field, FormError } from '@/components/field'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { ApiError, auth } from '@/lib/api'
import { useAction } from '@/lib/queries'

let open: ((answer: (done: boolean) => void) => void) | undefined

/** Runs the action. If the sign-in is too long ago, asks for the password and tries once more. */
export async function withPassword<T>(action: () => Promise<T>): Promise<T> {
  try {
    return await action()
  } catch (error) {
    if (!(error instanceof ApiError) || error.code !== 'sign_in_again' || !open) throw error
    const done = await new Promise<boolean>((answer) => open?.(answer))
    if (!done) throw error
    return action()
  }
}

export function PasswordGate() {
  const [answer, setAnswer] = useState<((done: boolean) => void) | null>(null)
  const [password, setPassword] = useState('')
  const close = (done: boolean) => {
    answer?.(done)
    setAnswer(null)
    setPassword('')
    confirm.reset()
  }
  const confirm = useAction(() => auth('POST', 'auth/reauthenticate', { password }), {
    done: () => close(true),
    quiet: true,
  })
  useEffect(() => {
    open = (next) => setAnswer(() => next)
    return () => { open = undefined }
  }, [])
  return (
    <Dialog open={answer !== null} onOpenChange={(shown) => !shown && close(false)}>
      <DialogContent aria-describedby={undefined} className="max-w-sm">
        <DialogHeader><DialogTitle>Is it you?</DialogTitle></DialogHeader>
        <form className="grid gap-4" onSubmit={(event) => { event.preventDefault(); confirm.mutate() }}>
          <Field label="Your password" name="password" error={confirm.error}>
            {(parts) => (
              <Input {...parts} type="password" autoComplete="current-password" autoFocus required
                value={password} onChange={(event) => setPassword(event.target.value)} />
            )}
          </Field>
          <FormError error={confirm.error} fields={['password']} />
          <Button type="submit" disabled={confirm.isPending}>Continue</Button>
        </form>
      </DialogContent>
    </Dialog>
  )
}
