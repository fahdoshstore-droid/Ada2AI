#!/usr/bin/env node
/**
 * i18n guard for Ada2Physique.
 *  1. Every literal passed to t("…") must have an Arabic entry in src/i18n/ar.ts.
 *  2. No untranslated English text left directly in JSX (>Some text<) or in
 *     user-facing attributes (placeholder, title, aria-label, alt).
 * Exits 1 with a list of problems. Mark a deliberate exception with `i18n-ignore` on the line.
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const root = new URL("../src/", import.meta.url).pathname;
const arSrc = readFileSync(join(root, "i18n/ar.ts"), "utf8");
const keys = new Set();
for (const m of arSrc.matchAll(/^\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)')\s*:/gm)) {
  keys.add(JSON.parse(`"${(m[1] ?? m[2]).replace(/\\'/g, "'")}"`));
}

const files = [];
(function walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p);
    else if (/\.(tsx?|jsx?)$/.test(name) && !p.includes("/i18n/ar.ts")) files.push(p);
  }
})(root);

const problems = [];
const tCall = /\bt\(\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)'|`([^`$]*)`)/g;
// Text between a tag end and the next tag/brace, containing a Latin word of 2+ letters.
const jsxText = />\s*([^<>{}`;=()]*[A-Za-z]{2,}[^<>{}`;=()]*?)\s*(?=<|\{)/g;
const attr = /\b(placeholder|title|aria-label|alt)="([^"]*[A-Za-z]{2,}[^"]*)"/g;
const BRAND = /^(Ada2Physique|Ada2AI|Sport ID( ·)?|AI|SID|kg|cm|RPE|RIR|kcal|English|PRO|Ada|Physique|·|—)$/;
// lowercase technical samples (emails, URLs, tag lists) are the same in both languages
const TECHNICAL = /^[a-z0-9@.:\/, _+-]+$/;

for (const file of files) {
  const rel = relative(root, file);
  const src = readFileSync(file, "utf8");
  const lines = src.split("\n");
  for (const m of src.matchAll(tCall)) {
    const raw = m[1] ?? m[2] ?? m[3];
    const text = m[1] != null || m[2] != null ? JSON.parse(`"${raw.replace(/\\'/g, "'")}"`) : raw;
    if (!keys.has(text)) problems.push(`${rel}: no Arabic for t(${JSON.stringify(text)})`);
  }
  if (!rel.endsWith(".tsx")) continue;
  lines.forEach((line, i) => {
    if (line.includes("i18n-ignore")) return;
    const trimmed = line.trim();
    if (trimmed.startsWith("//") || trimmed.startsWith("*") || trimmed.startsWith("/*") || trimmed.startsWith("import ")) return;
    for (const m of line.matchAll(jsxText)) {
      const text = m[1].trim();
      if (!text || BRAND.test(text) || TECHNICAL.test(text)) continue;
      // skip TypeScript generics / type annotations / expressions mistaken for JSX text
      if (/^[\w.]+(\[\])?(\s*\|\s*[\w.]+(\[\])?)*$/.test(text) && !/\s/.test(text) && /^[A-Z]/.test(text) && line.includes("<" + text)) continue;
      if (/=>|&&|\|\||\?\s|:\s|\bconst\b|\breturn\b/.test(line.slice(0, m.index)) && !/^[A-Z][a-z]+( [a-z]+)+/.test(text)) continue;
      if (/^[a-z_]+$/.test(text) || /^[A-Z][A-Za-z]+$/.test(text) && line.match(/<\w+</)) continue;
      problems.push(`${rel}:${i + 1}: raw text ${JSON.stringify(text)}`);
    }
    for (const m of line.matchAll(attr)) {
      if (BRAND.test(m[2]) || TECHNICAL.test(m[2])) continue;
      problems.push(`${rel}:${i + 1}: raw ${m[1]}="${m[2]}"`);
    }
  });
}

if (problems.length) {
  console.error(problems.join("\n"));
  console.error(`\n✗ i18n: ${problems.length} problem(s)`);
  process.exit(1);
}
console.log(`✓ i18n: ${keys.size} Arabic entries, all text covered`);
