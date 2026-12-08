import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, statSync } from 'node:fs';
import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { tmpdir } from 'node:os';
import { extname, join, normalize, resolve, sep } from 'node:path';
import { chromium, type Browser } from 'playwright';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';

const ROOT = resolve(process.cwd(), '..');
const TYPES: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript',
  '.css': 'text/css',
  '.json': 'application/json',
};

let outDir: string;
let server: Server | undefined;
let browser: Browser | undefined;
let base: string;

/** Serve a directory over HTTP (module scripts do not load from file:// URLs). */
function serve(dir: string): Promise<Server> {
  const root = resolve(dir);
  const s = createServer((req, res) => {
    const url = new URL(req.url ?? '/', 'http://localhost');
    const file = normalize(join(root, url.pathname === '/' ? 'index.html' : decodeURIComponent(url.pathname)));
    try {
      if (!file.startsWith(root + sep) || !statSync(file).isFile()) throw new Error('not found');
      res.writeHead(200, { 'content-type': TYPES[extname(file)] ?? 'application/octet-stream' });
      res.end(readFileSync(file));
    } catch {
      res.writeHead(404).end('not found');
    }
  });
  return new Promise((done) => s.listen(0, '127.0.0.1', () => { done(s); }));
}

beforeAll(async () => {
  outDir = mkdtempSync(join(tmpdir(), 'codetour-e2e-'));
  // Build a real tour of a fixture repository with the Python engine and the freshly built viewer.
  execFileSync(
    'uv',
    ['run', '--project', ROOT, 'codetour', 'build', join(ROOT, 'tests/fixtures/repos/fastapi-service'), '-o', outDir, '--viewer', join(ROOT, 'viewer/dist'), '--no-cache'],
    { stdio: 'pipe' },
  );
  server = await serve(outDir);
  base = `http://127.0.0.1:${String((server.address() as AddressInfo).port)}`;
  const executablePath = process.env.CODETOUR_CHROMIUM_PATH;
  browser = await chromium.launch({ ...(executablePath ? { executablePath } : {}) });
}, 120_000);

afterAll(async () => {
  await browser?.close();
  const s = server;
  if (s) await new Promise<void>((done) => s.close(() => { done(); }));
  rmSync(outDir, { recursive: true, force: true });
});

describe('built tour site', () => {
  it('renders the tour without errors and navigates by keyboard, links and the minimap', async () => {
    if (!browser) throw new Error('browser did not start');
    const page = await browser.newPage();
    const problems: string[] = [];
    page.on('pageerror', (e) => problems.push(e.message));
    page.on('console', (m) => {
      if (m.type() === 'error') problems.push(m.text());
    });

    await page.goto(base);
    const counter = page.getByText(/^Stop 1 of \d+$/);
    await counter.waitFor();
    const total = Number(/of (\d+)/.exec((await counter.textContent()) ?? '')?.[1]);
    expect(total).toBeGreaterThan(3);
    await page.getByLabel(/^Code for/).waitFor();

    await page.keyboard.press('ArrowRight');
    await page.getByText(`Stop 2 of ${String(total)}`).waitFor();

    const map = page.getByRole('group', { name: 'Dependency map' });
    await map.waitFor();
    expect(await map.locator('a').count()).toBe(total);
    await map.locator('a[href="#/stop/4"]').click();
    await page.getByText(`Stop 4 of ${String(total)}`).waitFor();
    expect(await map.locator('a[aria-current="step"]').getAttribute('href')).toBe('#/stop/4');

    await page.goto(`${base}/#/stop/3`);
    await page.getByText(`Stop 3 of ${String(total)}`).waitFor();

    expect(problems).toEqual([]);
    await page.close();
  });

  it('writes the tour data next to the page', async () => {
    const response = await fetch(`${base}/tour.json`);
    expect(response.ok).toBe(true);
    const tour = (await response.json()) as { schema_version: number; chapters: unknown[] };
    expect(tour.schema_version).toBe(1);
    expect(tour.chapters.length).toBeGreaterThan(0);
  });
});
