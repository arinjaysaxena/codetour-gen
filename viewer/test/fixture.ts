import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { parseBundle, type Bundle } from '../src/model.js';

const golden = resolve(process.cwd(), '../tests/golden/tours/fastapi-service.tour.json');

/** The real golden tour from the engine, with small made-up sources for the files its stops show. */
export function fastapiBundle(): Bundle {
  const tour: unknown = JSON.parse(readFileSync(golden, 'utf8'));
  const source = Array.from({ length: 40 }, (_, i) => `line_${String(i + 1)} = ${String(i + 1)}  # <b>`).join('\n');
  const paths = new Set<string>();
  const stops = (tour as { chapters: { stops: { path: string }[] }[] }).chapters.flatMap((c) => c.stops);
  for (const s of stops) paths.add(s.path);
  return parseBundle({ tour, sources: Object.fromEntries([...paths].map((p) => [p, source])) });
}
