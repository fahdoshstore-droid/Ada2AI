import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const source = readFileSync(resolve(import.meta.dirname, 'AuthContext.tsx'), 'utf8')

describe('AuthContext auth-state callback', () => {
  it('does not await work or start a Supabase query from onAuthStateChange', () => {
    const callback = source
      .split('supabase.auth.onAuthStateChange((_event, nextSession) => {')[1]
      ?.split('\n      })')[0]

    expect(callback).toBeDefined()
    expect(callback).not.toMatch(/\bawait\b/)
    expect(callback).not.toMatch(/supabase\.(?:auth|from|schema)/)
  })

  it('restores the initial session before registering the auth listener', () => {
    const initialRead = source.indexOf('await supabase.auth.getSession()')
    const listener = source.indexOf('const { data } = supabase.auth.onAuthStateChange')

    expect(initialRead).toBeGreaterThan(-1)
    expect(listener).toBeGreaterThan(initialRead)
    expect(source).toContain('if (cancelled) return')
  })

  it('does not let an initial session result overwrite a newer session generation', () => {
    expect(source).toContain('const initializationGeneration = sessionGeneration.current')
    expect(source).toContain('sessionGeneration.current === initializationGeneration')
    expect(source).toContain('sessionGeneration.current += 1')
  })

  it('has a bounded initial-session fallback and safe listener cleanup', () => {
    expect(source).toContain('INITIAL_SESSION_TIMEOUT_MS')
    expect(source).toContain('window.clearTimeout(initialSessionTimeout)')
    expect(source).toContain('subscription?.unsubscribe()')
  })

  it('clears the UI session after successful sign-out even without an auth event', () => {
    expect(source).toContain('if (!error)')
    expect(source).toContain('setSession(null)')
    expect(source).toContain('setUser(null)')
    expect(source).toContain('finally {\n      setLoading(false)')
  })
})
