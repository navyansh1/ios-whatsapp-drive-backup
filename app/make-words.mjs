// Turns src/words/table.tsv, one row per text and one column per language, into the files the app loads.
import { readFileSync, writeFileSync } from 'node:fs';
const here = new URL('./src/words/', import.meta.url), [head, ...rows] = readFileSync(new URL('table.tsv', here), 'utf8').split('\n').filter(Boolean).map(line => line.split('\t'));
head.slice(1).forEach((name, i) => writeFileSync(new URL(`${name}.json`, here), JSON.stringify(Object.fromEntries(rows.map(row => [row[0], row[i + 1]])))));
