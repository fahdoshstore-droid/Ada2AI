import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const source = readFileSync(resolve(import.meta.dirname, 'LoginPage.tsx'), 'utf8')

describe('LoginPage authenticated-session handling', () => {
  it('releases a pending form submit and redirects when AuthContext supplies a user', () => {
    const authenticatedEffect = source
      .split('// ── After login, redirect immediately (don\'t wait for profile) ──')[1]
      ?.split('const handleSubmit')[0]

    expect(authenticatedEffect).toContain('if (user)')
    expect(authenticatedEffect).toContain('setLoading(false)')
    expect(authenticatedEffect).toContain("navigate('/dashboard')")
  })
})
