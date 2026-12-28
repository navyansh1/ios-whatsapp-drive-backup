// Turns src/words/table.tsv, one row per text and one column per language, into the files the app loads.
import { readFileSync, writeFileSync } from 'node:fs';
const here = new URL('./src/words/', import.meta.url), [head, ...rows] = readFileSync(new URL('table.tsv', here), 'utf8').split('\n').filter(Boolean).map(line => line.split('\t'));
// The privacy policy is the website's own text, without the part about the website itself.
for (const name of head) {
  const lines = readFileSync(new URL(`../site/texts/${name}.txt`, import.meta.url), 'utf8').split('\n').filter(line => /^p[1-68]: /.test(line)).map(line => line.replace(/^p\d: /, ''));
  writeFileSync(new URL(`privacy-${name}.json`, here), JSON.stringify(lines.map(line => [line.slice(0, line.indexOf('|')), line.slice(line.indexOf('|') + 1).replaceAll('<a ', '<a target="_blank" rel="noopener noreferrer" ')])));
}
head.slice(1).forEach((name, i) => writeFileSync(new URL(`${name}.json`, here), JSON.stringify(Object.fromEntries(rows.map(row => [row[0], row[i + 1]])))));
