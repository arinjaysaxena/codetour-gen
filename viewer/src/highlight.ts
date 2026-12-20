import { createHighlighterCore, type HighlighterCore } from 'shiki/core';
import { createJavaScriptRegexEngine } from 'shiki/engine/javascript';

const LANGUAGES: Record<string, { id: string; load: () => Promise<unknown> }> = {
  py: { id: 'python', load: () => import('shiki/langs/python.mjs') },
  ts: { id: 'typescript', load: () => import('shiki/langs/typescript.mjs') },
  tsx: { id: 'tsx', load: () => import('shiki/langs/tsx.mjs') },
  js: { id: 'javascript', load: () => import('shiki/langs/javascript.mjs') },
  jsx: { id: 'jsx', load: () => import('shiki/langs/jsx.mjs') },
  java: { id: 'java', load: () => import('shiki/langs/java.mjs') },
  go: { id: 'go', load: () => import('shiki/langs/go.mjs') },
  rs: { id: 'rust', load: () => import('shiki/langs/rust.mjs') },
  cs: { id: 'csharp', load: () => import('shiki/langs/csharp.mjs') },
  kt: { id: 'kotlin', load: () => import('shiki/langs/kotlin.mjs') },
  php: { id: 'php', load: () => import('shiki/langs/php.mjs') },
  rb: { id: 'ruby', load: () => import('shiki/langs/ruby.mjs') },
  swift: { id: 'swift', load: () => import('shiki/langs/swift.mjs') },
  scala: { id: 'scala', load: () => import('shiki/langs/scala.mjs') },
  ex: { id: 'elixir', load: () => import('shiki/langs/elixir.mjs') },
  dart: { id: 'dart', load: () => import('shiki/langs/dart.mjs') },
  hs: { id: 'haskell', load: () => import('shiki/langs/haskell.mjs') },
  fs: { id: 'fsharp', load: () => import('shiki/langs/fsharp.mjs') },
  sh: { id: 'bash', load: () => import('shiki/langs/bash.mjs') },
  pl: { id: 'perl', load: () => import('shiki/langs/perl.mjs') },
  ml: { id: 'ocaml', load: () => import('shiki/langs/ocaml.mjs') },
  jl: { id: 'julia', load: () => import('shiki/langs/julia.mjs') },
  zig: { id: 'zig', load: () => import('shiki/langs/zig.mjs') },
  lua: { id: 'lua', load: () => import('shiki/langs/lua.mjs') },
  c: { id: 'c', load: () => import('shiki/langs/c.mjs') },
  cpp: { id: 'cpp', load: () => import('shiki/langs/cpp.mjs') },
  json: { id: 'json', load: () => import('shiki/langs/json.mjs') },
};
const ALIASES: Record<string, string> = { mjs: 'js', cjs: 'js', mts: 'ts', cts: 'ts', pyi: 'py',
  exs: 'ex',
  bash: 'sh',
  fsx: 'fs',
  pm: 'pl',
  t: 'pl',
  psgi: 'pl',
  h: 'c',
  cc: 'cpp',
  cxx: 'cpp',
  hh: 'cpp',
  hpp: 'cpp',
  hxx: 'cpp',
};

export type ThemeName = 'light' | 'dark';
const THEMES: Record<ThemeName, string> = { light: 'github-light', dark: 'github-dark' };

/** Language key for a file path, or undefined when it should be shown as plain text. */
export function languageFor(path: string): string | undefined {
  const dot = path.lastIndexOf('.');
  if (dot < 0) return undefined;
  const ext = path.slice(dot + 1).toLowerCase();
  const key = ALIASES[ext] ?? ext;
  return key in LANGUAGES ? key : undefined;
}

let highlighter: Promise<HighlighterCore> | undefined;

function getHighlighter(): Promise<HighlighterCore> {
  highlighter ??= createHighlighterCore({
    themes: [import('shiki/themes/github-light.mjs'), import('shiki/themes/github-dark.mjs')],
    langs: [],
    engine: createJavaScriptRegexEngine(),
  });
  return highlighter;
}

export interface HighlightedLine {
  /** 1-based line number in the file. */
  number: number;
  /** HTML for the line's tokens (already escaped), or the escaped text for plain files. */
  html: string;
}

export function escapeHtml(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/** Highlight whole-file source and return per-line HTML, falling back to escaped plain text on any failure. */
export async function highlightLines(source: string, path: string, theme: ThemeName): Promise<HighlightedLine[]> {
  const lines = source.split(/\r?\n/);
  const plain = (): HighlightedLine[] => lines.map((text, i) => ({ number: i + 1, html: escapeHtml(text) }));
  const key = languageFor(path);
  const lang = key ? LANGUAGES[key] : undefined;
  if (!lang) return plain();
  try {
    const hl = await getHighlighter();
    if (!hl.getLoadedLanguages().includes(lang.id)) await hl.loadLanguage(lang.load() as Parameters<HighlighterCore['loadLanguage']>[0]);
    const tokens = hl.codeToTokensBase(source, { lang: lang.id, theme: THEMES[theme] });
    return tokens.map((line, i) => ({
      number: i + 1,
      html: line.map((t) => (t.color ? `<span style="color:${t.color}">${escapeHtml(t.content)}</span>` : escapeHtml(t.content))).join(''),
    }));
  } catch {
    return plain();
  }
}
