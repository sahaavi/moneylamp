import { expect, it } from 'vitest'
import { changesOf, bodyOf, emptyValues, valuesOf } from './entry-values'
import { openIn, partOf, seenBy } from './shared'
import type { Entry, Group, SharedEntry } from './types'

const group = { people: [{ name: 'Robin', me: true }, { name: 'Sam', me: false }] } as Group
const row = (part: Partial<SharedEntry>) =>
  ({ entry: null, kind: 'expense', name: 'Lemon Tree', paid_by: 'Sam', i_paid: false, for: ['Robin', 'Sam'], ...part }) as SharedEntry

it('says who paid whom, seen from the person at the screen', () => {
  expect(seenBy(group, row({ kind: 'transfer', for: ['Robin'] }))).toMatchObject({ title: 'Sam paid you', asked: true })
  expect(seenBy(group, row({ kind: 'transfer', i_paid: true, for: ['Sam'], entry: 4 }))).toMatchObject({ title: 'You paid Sam', asked: false })
  expect(seenBy(group, row({}))).toMatchObject({ detail: 'Sam paid · split 2 ways', asked: false })
  expect(seenBy(group, row({ for: ['Robin'] })).detail).toBe('Sam paid · for you')
})

it('knows what still waits for an answer in a group', () => {
  const flat = { ...group, balance: '509.56', currency: 'CAD' }
  expect(openIn(flat, '909.56')).toBe('400')
  expect(openIn(flat, '109.56')).toBe('400')
  expect(openIn(flat, '509.56')).toBeUndefined()
  expect(openIn(undefined, '509.56')).toBeUndefined()
})

const share = (name: string, amount: string, weight = 1) => ({ name, amount, weight })
const split = { group: 'Flat', group_id: 7, paid_by: 'Sam', total: '90.00', currency: 'CAD', added_by: 'me', shares: [share('me', '45.00'), share('Sam', '45.00')] }
const entry = { id: 1, date: '2026-12-05', kind: 'expense', merchant: 'Lemon Tree', note: '', bank_text: '', account: 'Flat', amount: '45.00', currency: 'CAD', category: 'Eating out', split } as Entry

it('shows the whole price in the form, and only the own part in lists', () => {
  expect(partOf(entry)).toBe('45.00')
  expect(valuesOf(entry)).toMatchObject({ amount: '90.00', account: '', split: { group: 7, paid_by: 'Sam', people: ['me', 'Sam'], amounts: null } })
  const uneven = { ...entry, split: { ...split, shares: [share('me', '30.00'), share('Sam', '60.00', 2)] } }
  expect(valuesOf(uneven).split?.amounts).toEqual({ me: '30.00', Sam: '60.00' })
})

it('sends who paid and the parts, and an account only for what this person paid', () => {
  const flat = { group: 7, paid_by: 'me', people: ['me', 'Sam'], amounts: null }
  const values = { ...emptyValues('Chequing'), amount: '90', split: flat }
  expect(bodyOf(values)).toMatchObject({ account: 'Chequing', split: { group: 7, paid_by: 'me', parts: { me: '1', Sam: '1' } } })
  expect(bodyOf({ ...values, split: { ...flat, paid_by: 'Sam' } })).not.toHaveProperty('account')
  expect(bodyOf({ ...values, split: { ...flat, amounts: { me: '90', Sam: '' } } }).split).toEqual({ group: 7, paid_by: 'me', amounts: { me: '90' } })
  expect(bodyOf({ ...values, kind: 'income' })).not.toHaveProperty('split')
})

it('takes a split away when nobody shares it any more', () => {
  const start = valuesOf(entry)
  expect(changesOf(start, start)).toEqual({})
  expect(changesOf(start, { ...start, split: null, account: 'Visa' })).toEqual({ split: null, account: 'Visa' })
})
