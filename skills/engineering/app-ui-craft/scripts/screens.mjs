#!/usr/bin/env node
// Photographs app screens at several widths in light and dark, reports sideways scroll and console
// errors per shot, and builds one contact sheet per path when ImageMagick is installed.
//
//   node screens.mjs --base http://127.0.0.1:5173 --paths /,/expenses,/settings --out design-pictures/run1
//        [--widths 390,1440] [--schemes light,dark] [--full] [--wait 800] [--setup signin.mjs]
//
// --setup names a module whose default export, async (page, base), runs once per browser context
// before the shots: sign in, pick a theme, load sample data. It must end by waiting for something only
// the signed-in app shows (a nav link), or the shots photograph the sign-in page and still pass.
//
// Run it from the app's own folder: it loads Playwright from that project's node_modules.
// Exit 1 when any shot scrolls sideways or logs a console error.

import { createRequire } from 'node:module';
import { mkdirSync, existsSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import path from 'node:path';

const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, a, i, all) => {
    if (a.startsWith('--')) acc.push([a.slice(2), all[i + 1] && !all[i + 1].startsWith('--') ? all[i + 1] : true]);
    return acc;
  }, []),
);
if (!args.base || !args.paths || !args.out) {
  console.error('usage: node screens.mjs --base <url> --paths /a,/b --out <folder> [--widths 390,1440] [--schemes light,dark] [--full] [--wait ms]');
  process.exit(2);
}
const widths = String(args.widths ?? '390,1440').split(',').map(Number);
const schemes = String(args.schemes ?? 'light,dark').split(',');
const paths = String(args.paths).split(',');
const wait = Number(args.wait ?? 800);
const setup = args.setup ? (await import(path.resolve(String(args.setup)))).default : null;
const out = path.resolve(String(args.out));
mkdirSync(out, { recursive: true });

const require = createRequire(path.join(process.cwd(), 'noop.js'));
let chromium;
try {
  ({ chromium } = require('playwright'));
} catch {
  ({ chromium } = require('@playwright/test'));
}

const slug = (p) => (p === '/' ? 'home' : p.replace(/^\//, '').replace(/[^a-z0-9]+/gi, '-'));
const browser = await chromium.launch();
let problems = 0;
const shots = {};
for (const scheme of schemes) {
  for (const width of widths) {
    const ctx = await browser.newContext({
      viewport: { width, height: width < 700 ? 844 : 900 },
      colorScheme: scheme,
      deviceScaleFactor: width < 700 ? 2 : 1,
      hasTouch: width < 700,
    });
    const page = await ctx.newPage();
    if (setup) await setup(page, String(args.base));
    for (const p of paths) {
      const errors = [];
      page.removeAllListeners('console');
      page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
      await page.goto(new URL(p, String(args.base)).href, { waitUntil: 'networkidle' });
      await page.waitForTimeout(wait);
      const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      const file = path.join(out, `${slug(p)}-${width}-${scheme}.png`);
      await page.screenshot({ path: file, fullPage: Boolean(args.full) });
      (shots[slug(p)] ??= []).push(file);
      const flags = [over > 0 ? `scrolls sideways by ${over}px` : '', errors.length ? `${errors.length} console errors: ${errors[0].slice(0, 120)}` : '']
        .filter(Boolean)
        .join('; ');
      if (flags) problems++;
      console.log(`${flags ? 'FAIL' : 'ok  '} ${p} ${width} ${scheme}${flags ? `: ${flags}` : ''}`);
    }
    await ctx.close();
  }
}
await browser.close();

const magick = ['magick', 'montage'].find((bin) => {
  try {
    execFileSync('which', [bin], { stdio: 'ignore' });
    return true;
  } catch {
    return false;
  }
});
if (magick) {
  for (const [name, files] of Object.entries(shots)) {
    const sheet = path.join(out, `sheet-${name}.png`);
    const cmd = [...(magick === 'magick' ? ['montage'] : []), '-label', '%t', ...files];
    execFileSync(magick, [...cmd, '-tile', `${widths.length * schemes.length}x`, '-geometry', '+12+12', '-background', '#888', sheet]);
    if (existsSync(sheet)) console.log(`sheet ${sheet}`);
  }
}
console.log(`${problems ? problems + ' shots with problems' : 'no problems'}; pictures in ${out}. Now open them and look.`);
process.exit(problems ? 1 : 0);
