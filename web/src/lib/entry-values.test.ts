import { expect, it } from 'vitest'
import { bodyOf, changesOf, emptyValues, rowOf, valuesOf, valuesOfCheck } from './entry-values'
import type { Check, Entry } from './types'

const entry: Entry = {
  id: 1, date: '2026-12-05', kind: 'expense', merchant: 'Oak Street Grocer', note: '', bank_text: '',
  account: 'Visa', amount: '64.20', currency: 'CAD', category: 'Groceries',
  lines: [{ category: 'Groceries', amount: '64.20' }],
}

it('leaves the category out when none was chosen, so the app can use the remembered one', () => {
  expect(bodyOf({ ...emptyValues('Visa'), amount: '4.50' })).not.toHaveProperty('category')
})

it('sends a transfer without a category', () => {
  const values = { ...emptyValues('Chequing'), kind: 'transfer' as const, to_account: 'Visa', category: 'Fun' }
  expect(bodyOf(values)).toMatchObject({ account: 'Chequing', to_account: 'Visa' })
  expect(bodyOf(values)).not.toHaveProperty('category')
})

it('sends only what changed', () => {
  const start = valuesOf(entry)
  expect(changesOf(start, start)).toEqual({})
  expect(changesOf(start, { ...start, category: 'Eating out' })).toEqual({ category: 'Eating out' })
})

it('keeps a split as lines', () => {
  const lines = [{ category: 'Groceries', amount: '60' }, { category: 'Fun', amount: '4.20' }]
  expect(valuesOf({ ...entry, category: null, lines })).toMatchObject({ category: null, lines })
})

it('reads money that arrives on the account of a waiting row', () => {
  const check = { account: 'Visa', row: { kind: 'transfer', from_account: 'Chequing', amount: '240' } } as unknown as Check
  expect(valuesOfCheck(check)).toMatchObject({ account: 'Chequing', to_account: 'Visa' })
})

const check = (row: Check['row']) => ({ account: 'US card', row }) as Check

it('keeps the two amounts of a waiting transfer apart, whichever way it goes', () => {
  const arrives = check({ kind: 'transfer', from_account: 'Chequing', amount: '100.00', other_amount: '137.00', date: '2026-12-05' })
  const form = valuesOfCheck(arrives)
  expect(form).toMatchObject({ account: 'Chequing', amount: '137.00', to_account: 'US card', to_amount: '100.00' })
  expect(rowOf(form, 'US card')).toMatchObject({ amount: '100.00', other_amount: '137.00', from_account: 'Chequing', to_account: null })
  const leaves = check({ kind: 'transfer', to_account: 'Chequing', amount: '100.00', other_amount: '137.00', date: '2026-12-05' })
  expect(valuesOfCheck(leaves)).toMatchObject({ account: 'US card', amount: '100.00', to_amount: '137.00' })
  expect(rowOf(valuesOfCheck(leaves), 'US card')).toMatchObject({ amount: '100.00', other_amount: '137.00', from_account: null, to_account: 'Chequing' })
})

it('sends what arrived together with a new amount', () => {
  const start = { ...emptyValues('Chequing'), kind: 'transfer' as const, amount: '137', to_account: 'US card', to_amount: '100' }
  expect(changesOf(start, { ...start, amount: '140' })).toEqual({ amount: '140', to_amount: '100' })
  expect(changesOf(start, { ...start, note: 'x' })).toEqual({ note: 'x' })
})

it('goes back from parts to one category, or to none', () => {
  const lines = [{ category: 'Groceries', amount: '60', home_amount: '80' }, { category: 'Fun', amount: '4.20' }]
  const start = valuesOf({ ...entry, category: null, lines })
  expect(start.lines?.[0]).toEqual({ category: 'Groceries', amount: '60' })
  expect(changesOf(start, { ...start, lines: null, category: 'Fun' })).toEqual({ category: 'Fun', lines: null })
  expect(changesOf(start, { ...start, lines: null })).toEqual({ category: null, lines: null })
})

it('says that a waiting row is shared, and lets the person take that away', () => {
  const equal = check({ amount: '90.00', split: { group: 7, paid_by: 'me', parts: { me: '1', Sam: '1' } } })
  expect(valuesOfCheck(equal).split).toEqual({ group: 7, paid_by: 'me', people: ['me', 'Sam'], amounts: null })
  expect(rowOf(valuesOfCheck(equal), 'US card').split).toEqual({ group: 7, paid_by: 'me', parts: { me: '1', Sam: '1' } })
  expect(rowOf({ ...valuesOfCheck(equal), split: null }, 'US card').split).toBeNull()
  const uneven = check({ amount: '90.00', split: { group: 7, paid_by: 'Sam', amounts: { me: '30.00', Sam: '60.00' } } })
  expect(valuesOfCheck(uneven).split).toMatchObject({ paid_by: 'Sam', amounts: { me: '30.00', Sam: '60.00' } })
})

it('leaves the name open when only the bank said something', () => {
  expect(valuesOfCheck(check({ amount: '9.00', description: 'POS 4411 OAK ST' })).merchant).toBe('')
})
