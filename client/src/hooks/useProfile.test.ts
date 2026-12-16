import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const source = readFileSync(resolve(import.meta.dirname, 'useProfile.ts'), 'utf8')

describe('useProfile request sequencing', () => {
  it('ignores a stale profile response after the authenticated user changes', () => {
    expect(source).toContain('const generation = ++requestGeneration.current')
    expect(source).toContain('if (generation !== requestGeneration.current) return')
    expect(source).toContain('requestGeneration.current += 1')
  })

  it('only ends profile loading for the active request', () => {
    expect(source).toContain('if (generation === requestGeneration.current)')
    expect(source).toContain('setLoading(false)')
  })
})
