#!/usr/bin/env node
// Check that every relative Markdown link in tracked .md files points to an
// existing file or directory. Run from the repository root:
//   node .github/scripts/check-links.cjs
// Exits 1 and lists each broken link, or prints a count and exits 0.
'use strict';
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

const files = execFileSync('git', ['ls-files', '-z', '--', '*.md'], { encoding: 'utf8' })
  .split('\0')
  .filter(Boolean);

const link = /\]\(([^)\s]+)(?:\s+"[^"]*")?\)/g;
let checked = 0;
const broken = [];

for (const file of files) {
  const text = fs.readFileSync(file, 'utf8').replace(/```[\s\S]*?```/g, '').replace(/`[^`\n]*`/g, '');
  for (const match of text.matchAll(link)) {
    const target = match[1];
    if (/^[a-z][a-z0-9+.-]*:/i.test(target) || target.startsWith('#')) continue;
    const rel = decodeURIComponent(target.split('#')[0]);
    if (!rel) continue;
    checked += 1;
    const resolved = path.normalize(path.join(path.dirname(file), rel));
    if (!fs.existsSync(resolved)) broken.push(`${file}: ${target}`);
  }
}

if (broken.length) {
  console.error(`${broken.length} broken relative link(s):\n${broken.join('\n')}`);
  process.exit(1);
}
console.log(`${checked} relative link(s) in ${files.length} file(s) resolve.`);
