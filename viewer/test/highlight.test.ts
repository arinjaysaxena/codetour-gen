import { describe, expect, it } from 'vitest';
import { escapeHtml, highlightLines, languageFor } from '../src/highlight.js';

describe('languageFor', () => {
  it('maps extensions and aliases, and gives up on unknown files', () => {
    expect(languageFor('app/main.py')).toBe('py');
    expect(languageFor('src/index.MTS')).toBe('ts');
    expect(languageFor('Makefile')).toBeUndefined();
    expect(languageFor('notes.txt')).toBeUndefined();
  });

  it('highlights Dart sources', async () => {
    expect(languageFor('lib/src/routes.dart')).toBe('dart');
    const lines = await highlightLines('class A {}\nvoid main() {}\n', 'a.dart', 'dark');
    expect(lines[0]?.html).toContain('style="color:');
  });

  it('highlights Haskell sources', async () => {
    expect(languageFor('src/Shop/Routes.hs')).toBe('hs');
    const lines = await highlightLines('module Main where\nmain :: IO ()\n', 'Main.hs', 'dark');
    expect(lines[0]?.html).toContain('style="color:');
  });

  it('highlights Zig sources', async () => {
    expect(languageFor('src/routes.zig')).toBe('zig');
    const lines = await highlightLines('const A = struct {};\npub fn main() void {}\n', 'a.zig', 'dark');
    expect(lines[0]?.html).toContain('style="color:');
  });

  it('highlights Julia sources', async () => {
    expect(languageFor('src/Models.jl')).toBe('jl');
    const lines = await highlightLines('struct A end\nfunction f(x) end\n', 'a.jl', 'dark');
    expect(lines[0]?.html).toContain('style="color:');
  });

  it('highlights OCaml sources', async () => {
    expect(languageFor('lib/models.ml')).toBe('ml');
    const lines = await highlightLines('let f x = x\ntype t = A | B\n', 'a.ml', 'dark');
    expect(lines[0]?.html).toContain('style="color:');
  });

  it('highlights shell scripts', async () => {
    expect(languageFor('bin/backup.sh')).toBe('sh');
    expect(languageFor('lib/log.bash')).toBe('sh');
    const lines = await highlightLines('#!/usr/bin/env bash\nbuild() { echo "$1"; }\n', 'a.sh', 'dark');
    expect(lines[1]?.html).toContain('style="color:');
  });

  it('highlights F# sources', async () => {
    expect(languageFor('src/Order.fs')).toBe('fs');
    expect(languageFor('scripts/build.fsx')).toBe('fs');
    const lines = await highlightLines('module Shop.Money\nlet format (x: decimal) = string x\n', 'a.fs', 'dark');
    expect(lines[1]?.html).toContain('style="color:');
  });

  it('highlights Perl sources', async () => {
    expect(languageFor('lib/Shop/Order.pm')).toBe('pl');
    expect(languageFor('bin/run.pl')).toBe('pl');
    expect(languageFor('t/orders.t')).toBe('pl');
    expect(languageFor('app.psgi')).toBe('pl');
    const lines = await highlightLines('package Shop;\nsub f { my $x = shift; return $x }\n1;\n', 'a.pm', 'dark');
    expect(lines[0]?.html).toContain('style="color:');
  });

  it('highlights Lua sources', async () => {
    expect(languageFor('models/order.lua')).toBe('lua');
    const lines = await highlightLines('local M = {}\nreturn M\n', 'm.lua', 'dark');
    expect(lines[0]?.html).toContain('style="color:');
  });

  it('highlights Elixir sources and scripts', async () => {
    expect(languageFor('lib/shop/orders.ex')).toBe('ex');
    expect(languageFor('test/orders_test.exs')).toBe('ex');
    const lines = await highlightLines('defmodule A do\nend\n', 'a.ex', 'light');
    expect(lines[0]?.html).toContain('style="color:');
  });
});

describe('highlightLines', () => {
  it('returns one entry per line with escaped, coloured tokens', async () => {
    const lines = await highlightLines('def f():\n    return "<x>"\n', 'a.py', 'light');
    expect(lines.map((l) => l.number)).toEqual([1, 2, 3]);
    expect(lines[0]?.html).toContain('style="color:');
    expect(lines[1]?.html).toContain('&lt;x&gt;');
    expect(lines[1]?.html).not.toContain('<x>');
  });

  it('shows unsupported files as escaped plain text', async () => {
    const lines = await highlightLines('a < b\r\nc', 'notes.txt', 'dark');
    expect(lines).toEqual([
      { number: 1, html: 'a &lt; b' },
      { number: 2, html: 'c' },
    ]);
    expect(escapeHtml('"&')).toBe('&quot;&amp;');
  });
});
