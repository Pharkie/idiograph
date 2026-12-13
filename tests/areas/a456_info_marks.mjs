// Area 456's driver: the (i) info mark in the statements tab's View menu, Nudges, in Playwright's Chromium and WebKit (WebKit
// standing in for the app's WKWebView) at 1280 by 800: hover, a click, a second click, Escape and a press outside, and where the
// tip lies. One JSON line, per engine. node a456_info_marks.mjs <server address> [shot path] (infomark, 13 December 2026).
import { createRequire } from 'module';
import { execSync } from 'child_process';

const url = process.argv[2];
const shot = process.argv[3] || '';
let pw;
try { pw = createRequire(import.meta.url)(execSync('npm root -g').toString().trim() + '/playwright'); } catch (e) { console.log(JSON.stringify({ none: true })); process.exit(0); }
const out = {};
for (const engine of ['chromium', 'webkit']) {
  let b;
  try { b = await pw[engine].launch(engine === 'chromium' ? { args: ['--use-mock-keychain', '--password-store=basic'] } : {}); } catch (e) { out[engine] = { none: String(e).slice(0, 120) }; continue; }
  try {
    const p = await b.newPage({ viewport: { width: 1280, height: 800 } });
    await p.goto(url);
    await p.waitForTimeout(2000);
    await p.locator('button', { hasText: /^Experiential stateme/ }).first().click();
    await p.waitForTimeout(2500);
    await p.click('#btn-view');
    await p.waitForTimeout(600);
    const st = () => p.evaluate(() => {
      const m = document.querySelector('#view-nudges .info-mark'); const t = m.nextElementSibling; const r = t.getBoundingClientRect();
      const shown = getComputedStyle(t).display !== 'none' && r.width > 0;
      const mr = m.getBoundingClientRect();
      const inside = r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight;
      // the tip is not cut by the menu: the element at its middle is the tip
      const hit = shown ? document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2) : null;
      return { shown, inside, open: m.classList.contains('open'), menu: !document.getElementById('view-menu').hidden,
        expanded: m.getAttribute('aria-expanded'), beside: shown && Math.abs(r.right - mr.right) < 12 && (Math.abs(r.top - mr.bottom) < 12 || Math.abs(mr.top - r.bottom) < 12),
        seen: !!hit && (hit === t || t.contains(hit) || hit.closest('.view-menu') !== null) };
    });
    const m = p.locator('#view-nudges .info-mark').first();
    const o = {};
    o.start = await st();
    await m.hover(); await p.waitForTimeout(250); o.hover = await st();
    await m.click(); await p.waitForTimeout(250); o.click1 = await st();
    await m.click(); await p.waitForTimeout(250); o.click2 = await st();
    await m.click(); await p.waitForTimeout(250); o.click3 = await st();
    await p.keyboard.press('Escape'); await p.waitForTimeout(250); o.escape = await st();
    await p.mouse.move(700, 600);
    await m.click(); await p.waitForTimeout(250);
    if (engine === 'webkit' && shot) { o.opened = await st(); await p.screenshot({ path: shot }); }
    await p.mouse.click(1000, 700); await p.waitForTimeout(250); o.outside = await st();
    out[engine] = o;
  } catch (e) { out[engine] = { error: String(e).slice(0, 300) }; }
  await b.close();
}
console.log(JSON.stringify(out));
