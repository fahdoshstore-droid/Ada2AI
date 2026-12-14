#!/usr/bin/env node
/**
 * i18n guard for Ada2AI.
 *  1. Every t('…') key has an English entry in src/i18n/en.ts.
 *  2. No Arabic text is left outside t() in code (comments are ignored).
 *  3. No English entry is unused or has Arabic text in its value.
 * Lines containing `i18n-ignore` are skipped (data values stored in the DB, lookup keys).
 */
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'

const ROOT = new URL('../src', import.meta.url).pathname
const AR = /[؀-ۿ]/
const files = []
;(function walk(d) {
  for (const n of readdirSync(d)) {
    const p = join(d, n)
    if (statSync(p).isDirectory()) { if (n !== 'i18n') walk(p) }
    else if (/\.(ts|tsx)$/.test(n)) files.push(p)
  }
})(ROOT)

const enSrc = readFileSync(join(ROOT, 'i18n/en.ts'), 'utf8')
const entries = new Map()
for (const m of enSrc.matchAll(/^\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")\s*:\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)"|`([^`]*)`)\s*,?\s*$/gm)) {
  const k = (m[1] ?? m[2]).replace(/\\(.)/g, '$1')
  entries.set(k, (m[3] ?? m[4] ?? m[5] ?? '').replace(/\\(.)/g, '$1'))
}

const T_CALL = /\bt\(\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")/g
const problems = []
const used = new Set()
for (const f of files) {
  const rel = relative(ROOT, f)
  let inBlock = false
  readFileSync(f, 'utf8').split('\n').forEach((line, i) => {
    let l = line
    if (inBlock) { if (l.includes('*/')) { l = l.slice(l.indexOf('*/') + 2); inBlock = false } else return }
    // i18n-keys: a line listing Arabic values displayed via a dynamic t(value) call;
    // the scanner cannot see those calls, so the listed keys count as used.
    const dyn = line.match(/i18n-keys:\s*(.*)$/)
    if (dyn) for (const k of dyn[1].split('|')) { const key = k.trim(); if (key) used.add(key) }
    if (l.includes('i18n-ignore')) return
    for (const m of l.matchAll(T_CALL)) {
      const k = (m[1] ?? m[2]).replace(/\\(.)/g, '$1').replace(/\s+/g, ' ').trim()
      used.add(k)
      if (!entries.has(k)) problems.push(`${rel}:${i + 1}: no English for t('${k}')`)
    }
    l = l.replace(T_CALL, 't(').replace(/\{\/\*.*?\*\/\}/g, '').replace(/^\s*\/\*.*?\*\//, '').replace(/\s\/\*[^'"`]*?\*\/(?=\s|$|\})/g, '')
    // a block comment only opens at the start of a line (never inside a string like 'image/*')
    if (/^\s*\/\*/.test(l) && !l.includes('*/')) { inBlock = true; return }
    l = l.replace(/\/\/.*$/, (s) => (AR.test(s) ? '' : s))
    if (/^\s*\*/.test(l)) return
    if (AR.test(l)) problems.push(`${rel}:${i + 1}: Arabic outside t(): ${l.trim().slice(0, 90)}`)
  })
}
for (const [k, v] of entries) {
  if (AR.test(v)) problems.push(`en.ts: English entry contains Arabic: ${k.slice(0, 50)}`)
  if (!used.has(k)) problems.push(`en.ts: unused entry: ${k.slice(0, 60)}`)
}
if (problems.length) {
  console.log(problems.join('\n'))
  console.log(`\n✗ i18n: ${problems.length} problem(s)`)
  process.exit(1)
}
console.log(`✓ i18n: ${entries.size} English entries, all text covered`)
