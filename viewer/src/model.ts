import { z } from 'zod';

const span = z.object({ start: z.number().int().min(1), end: z.number().int().min(1) });

const neighbor = z.object({
  id: z.string(),
  name: z.string(),
  path: z.string(),
  line: z.number().int().min(1),
  signature: z.string(),
});

const narration = z.object({
  summary: z.string(),
  watch_out: z.array(z.string()).default([]),
  source: z.enum(['model', 'template']).default('template'),
  removed: z.array(z.string()).default([]),
});

const stop = z.object({
  number: z.number().int().min(1),
  symbol_id: z.string().nullable(),
  name: z.string(),
  kind: z.string(),
  path: z.string(),
  start_line: z.number().int().min(1),
  end_line: z.number().int().min(1),
  shown: z.array(span),
  signature: z.string(),
  role: z.string(),
  entry: z.object({ kind: z.string(), framework: z.string(), label: z.string() }).nullable().default(null),
  link_from_previous: z.object({ kind: z.string(), confidence: z.string() }).nullable().default(null),
  callers: z.array(neighbor).default([]),
  callees: z.array(neighbor).default([]),
  n_callers: z.number().int().min(0).default(0),
  n_callees: z.number().int().min(0).default(0),
  narration: narration.nullable().default(null),
});

const chapter = z.object({
  kind: z.enum(['entry', 'flow', 'domain', 'infrastructure']),
  title: z.string(),
  summary: narration.nullable().default(null),
  stops: z.array(stop),
});

export const tourSchema = z.object({
  schema_version: z.literal(1),
  repo: z.string(),
  depth: z.enum(['quick', 'standard', 'deep']),
  stats: z.object({ files: z.number(), symbols: z.number(), entry_points: z.number(), stops: z.number() }),
  chapters: z.array(chapter),
});

/** What `codetour build` embeds in the page: the tour plus the source text of every file it shows. */
export const bundleSchema = z.object({
  tour: tourSchema,
  sources: z.record(z.string(), z.string()),
});

export type Tour = z.infer<typeof tourSchema>;
export type Chapter = z.infer<typeof chapter>;
export type Stop = z.infer<typeof stop>;
export type Neighbor = z.infer<typeof neighbor>;
export type Bundle = z.infer<typeof bundleSchema>;

export class BundleError extends Error {}

/** Validate untrusted bundle data, turning schema failures into one readable message. */
export function parseBundle(raw: unknown): Bundle {
  if (raw === null || raw === undefined) throw new BundleError('This page has no tour data. Build it with `codetour build`.');
  const result = bundleSchema.safeParse(raw);
  if (!result.success) {
    const first = result.error.issues[0];
    throw new BundleError(`Invalid tour data at ${first ? first.path.join('.') : '?'}: ${first?.message ?? 'unknown error'}`);
  }
  return result.data;
}

/** Read the bundle embedded by the builder in `<script id="codetour-data">`. */
export function readEmbeddedBundle(doc: Document = document): Bundle {
  const el = doc.getElementById('codetour-data');
  const text = el?.textContent.trim();
  if (text === undefined || text === '') throw new BundleError('This page has no tour data. Build it with `codetour build`.');
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch {
    throw new BundleError('The embedded tour data is not valid JSON.');
  }
  return parseBundle(raw);
}

export function allStops(tour: Tour): Stop[] {
  return tour.chapters.flatMap((c) => c.stops);
}
