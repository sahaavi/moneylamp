import { toast } from 'sonner'
import { call } from './api'
import { queryClient } from './queries'

/** Everything can be taken back for a moment, so nothing needs an "Are you sure?". */
export function offerUndo(text: string, undo: () => Promise<unknown>) {
  toast(text, {
    duration: 8000,
    action: {
      label: 'Undo',
      onClick: async () => {
        try {
          await undo()
          await queryClient.invalidateQueries()
        } catch (error) {
          toast.error(error instanceof Error ? error.message : 'That did not work.')
        }
      },
    },
  })
}

export const undoAction = (action: number) => () => call('POST', `actions/${action}/undo`)
