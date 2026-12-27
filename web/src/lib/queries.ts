import { keepPreviousData, QueryClient, useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { ApiError, auth, get } from './api'
import type {
  Accounts, Agent, Balances, Bills, BookEvent, Category, Check, Device, Entries, Entry, Group, GroupPage, Look, Me, Plan, SignInMethod, Summary,
  Worth,
} from './types'

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400),
    },
  },
})

export const useAgents = () =>
  useQuery({
    queryKey: ['agents'],
    queryFn: () => get<{ agents: Agent[] }>('agents'),
    select: (answer) => answer.agents,
  })
export const useSignInMethods = () =>
  useQuery({ queryKey: ['sign-in methods'], queryFn: async () => (await auth('GET', 'account/authenticators')).data as SignInMethod[] })
export const useDevices = () =>
  useQuery({ queryKey: ['devices'], queryFn: async () => (await auth('GET', 'auth/sessions')).data as Device[] })
export const useMe = () => useQuery({ queryKey: ['me'], queryFn: () => get<Me>('me') })
/** Amounts in any other currency show its code, so 20 US dollars never look like 20 of your own. */
export const useHome = () => useMe().data?.book?.home_currency
export const useAccounts = () =>
  useQuery({ queryKey: ['accounts'], queryFn: () => get<Accounts>('accounts') })
export const useCategories = () =>
  useQuery({
    queryKey: ['categories'],
    queryFn: () => get<{ categories: Category[] }>('categories'),
    select: (answer) => answer.categories,
  })

export const useRules = () =>
  useQuery({
    queryKey: ['rules'],
    queryFn: () => get<{ rules: { id: number; when: string; category: string }[] }>('rules'),
    select: (answer) => answer.rules,
  })
export const useChecks = () =>
  useQuery({
    queryKey: ['checks'],
    queryFn: () => get<{ checks: Check[] }>('checks'),
    select: (answer) => answer.checks,
    // The agent works while the page is open.
    refetchInterval: 30_000,
  })

type SummaryAsk = {
  period?: string
  from?: string
  to?: string
  event?: string
  by: 'category' | 'merchant' | 'account' | 'month' | 'day'
  of?: 'spending' | 'income'
  compare?: 'true'
  limit?: number
}
export const useSummary = (ask: SummaryAsk) =>
  useQuery({ queryKey: ['summary', ask], queryFn: () => get<Summary>('summary', ask) })
export const useWorth = (months: number) =>
  useQuery({ queryKey: ['worth', months], queryFn: () => get<Worth>('worth', { months }) })
export const useBalances = (account: number) =>
  useQuery({ queryKey: ['balances', account], queryFn: () => get<Balances>(`accounts/${account}/balances`) })

export const useBills = () => useQuery({ queryKey: ['bills'], queryFn: () => get<Bills>('bills') })
export const useLook = (month: string) =>
  useQuery({ queryKey: ['look', month], queryFn: () => get<Look>('look', { month }) })
export const usePlan = (month: string) =>
  useQuery({ queryKey: ['plan', month], queryFn: () => get<Plan>('plan', { month }) })
export const useEvents = () =>
  useQuery({
    queryKey: ['events'],
    queryFn: () => get<{ events: BookEvent[] }>('events'),
    select: (answer) => answer.events,
  })

export const useGroups = () =>
  useQuery({
    queryKey: ['groups'],
    queryFn: () => get<{ groups: Group[] }>('groups'),
    select: (answer) => answer.groups,
  })
export const useGroup = (id: number, limit: number) =>
  useQuery({
    queryKey: ['groups', id, limit],
    queryFn: () => get<GroupPage>(`groups/${id}`, { limit }),
    placeholderData: keepPreviousData,
  })
export const useEntry = (id: number | null) =>
  useQuery({ queryKey: ['entry', id], queryFn: () => get<Entry>(`entries/${id}`), enabled: id !== null })

export type EntryFilters = Partial<Record<'text' | 'account' | 'category' | 'shop' | 'event' | 'since' | 'until', string>> & { limit?: number }
export const useEntries = (filters: EntryFilters) =>
  useQuery({ queryKey: ['entries', filters], queryFn: () => get<Entries>('entries', filters) })

/** The same, page by page, for the long list. */
export const useEntryPages = (filters: EntryFilters) =>
  useInfiniteQuery({
    queryKey: ['entries', 'pages', filters],
    queryFn: ({ pageParam }) => get<Entries>('entries', { ...filters, after: pageParam }),
    initialPageParam: '',
    getNextPageParam: (last) => last.next ?? undefined,
  })

/** Any change can move balances, totals and lists, so everything on screen is read again. */
export function useAction<Input = void, Output = unknown>(
  action: (input: Input) => Promise<Output>,
  { done, quiet }: { done?: (output: Output, input: Input) => void; quiet?: boolean } = {},
) {
  const client = useQueryClient()
  return useMutation<Output, Error, Input>({
    mutationFn: action,
    onSuccess: async (output, input) => {
      await client.invalidateQueries()
      done?.(output, input)
    },
    onError: (error) => {
      if (!quiet) toast.error(error.message)
    },
  })
}
