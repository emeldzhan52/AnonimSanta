import { describe, expect, it } from 'vitest'
import { readGameId } from './telegram'

describe('readGameId', () => {
  it('читает корректный id', () => {
    expect(readGameId('?game=42')).toBe(42)
  })

  it.each([
    '',
    '?game=',
    '?game=abc',
    '?game=0',
    '?game=-1',
    '?game=1e3',
    '?game=12abc',
    '?game=1.5',
    '?game=99999999999999999999',
    '?game=2147483648',
    '?game=%3Cscript%3E',
  ])('отклоняет подделку %s', (search) => {
    expect(readGameId(search)).toBeNull()
  })
})
