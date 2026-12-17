// Area 468's browser half: typing two spaces in a statement and in an interviewer's note gives one, a paste and an insertion
// of text close up their runs, the caret stays where it should, a line break stays, and Find keeps what is typed. The page's
// state is waited for, never a fixed time.
import { guards } from './guard.mjs';

const [, , url, executable, bookPath] = process.argv;
process.env.IDIOGRAPH_CHROME = executable;
const { launch } = await import('../../packaging/motion/chrome.mjs');
const out = { checks: [] };
const G = guards(out);
const browser = await G.within(launch(), 'opening Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(browser.newPage({ width: 1280, height: 900 }), 'opening a page'));
  const check = (name, ok, seen) => out.checks.push({ name, ok: !!ok, seen });
  const wait = async (label, test, arg) => {
    const until = Date.now() + 15000;
    do {
      if (await p.evaluate(test, arg)) return;
      await p.wait(60);
    } while (Date.now() < until);
    throw Error('Waiting for ' + label);
  };
  const key = async (text) => {
    // a real key press: a space is a key of its own, anything else goes in as text
    if (text === ' ') {
      for (const type of ['keyDown', 'keyUp']) {
        await p.cdp('Input.dispatchKeyEvent', { type, key: ' ', code: 'Space', windowsVirtualKeyCode: 32, text: type === 'keyDown' ? ' ' : undefined });
      }
    } else {
      await p.cdp('Input.insertText', { text });
    }
  };
  // a field of a screen not open: shown for typing, which is all the page's own handler on it needs
  const show = (sel) => p.evaluate((q) => { for (let e = document.querySelector(q); e; e = e.parentElement) { e.hidden = false; if (getComputedStyle(e).display === 'none') e.style.display = 'block'; } }, sel);
  const type = async (s) => { for (const ch of s) await key(ch); };
  const focus = (sel) => p.evaluate((q) => { const b = document.querySelector(q); b.focus(); b.setSelectionRange(b.value.length, b.value.length); }, sel);
  const clear = (sel) => p.evaluate((q) => { const b = document.querySelector(q); b.focus(); b.value = ''; }, sel);
  const value = (sel) => p.evaluate((q) => document.querySelector(q).value, sel);
  const caret = (sel) => p.evaluate((q) => { const b = document.querySelector(q); return [b.selectionStart, b.selectionEnd]; }, sel);

  await p.goto(url);
  await wait('Home with Rowan', () => !!document.querySelector('#hp-list li.pcard[data-case*="Rowan"]'));
  await p.evaluate(() => {
    const row = document.querySelector('#hp-list li.pcard[data-case*="Rowan"]');
    (row.querySelector('button.pc-es:not([disabled])') || row.querySelector('button[data-act="start"]') || row.querySelector('button:not(.pc-grip)')).click();
  });
  await wait('a statement box', () => !!document.querySelector('.pair-es'));
  const es = '.pair-es';

  // typing: two spaces in a statement are one
  await clear(es);
  await type('Dog  gone,   but');
  check('typing two and three spaces in a statement gives one each', (await value(es)) === 'Dog gone, but', await value(es));
  // a space at the start of nothing and a space after one at the end
  await type(' ');
  await type(' ');
  check('a second space typed at the end is ignored', (await value(es)) === 'Dog gone, but ', JSON.stringify(await value(es)));
  // the caret: typing a space in the middle beside a space is ignored and the caret stays
  await clear(es);
  await key('ab cd');
  await p.evaluate((q) => { const b = document.querySelector(q); b.setSelectionRange(3, 3); }, es);
  await type(' ');
  check('a space typed beside a space in the middle is ignored, the caret staying', (await value(es)) === 'ab cd' && (await caret(es)).join() === '3,3',
    [await value(es), await caret(es)]);
  // a space typed with a space after the caret goes in as ever (a word added in front of another), and the later text stays
  await p.evaluate((q) => { const b = document.querySelector(q); b.setSelectionRange(2, 2); }, es);
  await type(' ');
  check('a space typed with a space only after the caret goes in', (await value(es)) === 'ab  cd', await value(es));
  // deleting a word and typing another never joins the words, nor rewrites the value
  await clear(es);
  await key('a word b');
  await p.evaluate((q) => { const b = document.querySelector(q); b.setSelectionRange(2, 6); }, es);
  await p.cdp('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'Backspace', code: 'Backspace', windowsVirtualKeyCode: 8 });
  await p.cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Backspace', code: 'Backspace', windowsVirtualKeyCode: 8 });
  await key('new');
  check('a word deleted and another typed is not joined to the next', (await value(es)) === 'a new b', await value(es));
  // a space over a selection replaces it, whatever stands round it
  await clear(es);
  await key('a word b');
  await p.evaluate((q) => { const b = document.querySelector(q); b.setSelectionRange(2, 6); }, es);
  await type(' ');
  check('a space typed over a selection replaces it', (await value(es)) === 'a   b', await value(es));
  // old double spaces already in a field are not rewritten by typing elsewhere in it
  await clear(es);
  await p.evaluate((q) => { const b = document.querySelector(q); b.value = 'x  y'; b.setSelectionRange(4, 4); }, es);
  await key('z');
  check('typing in a field holding an old double space leaves it as it was', (await value(es)) === 'x  yz', await value(es));
  await clear(es);
  await key('ab cd');
  // a single space still goes in
  await p.evaluate((q) => { const b = document.querySelector(q); b.setSelectionRange(5, 5); }, es);
  await key('x');
  await p.evaluate((q) => { const b = document.querySelector(q); b.setSelectionRange(1, 1); }, es);
  await type(' ');
  check('a space between two letters still goes in, the caret after it', (await value(es)) === 'a b cdx' && (await caret(es)).join() === '2,2',
    [await value(es), await caret(es)]);

  // text put in whole, a paste's way in: runs close up, line breaks stay, the caret lands after the last word
  await clear(es);
  await key('Start ');
  await key('one   two    three');
  check('text put in with runs of spaces is closed up, and its leading run after a space is dropped',
    (await value(es)) === 'Start one two three', await value(es));
  check('the caret is at the end of what went in', (await caret(es)).join() === `${(await value(es)).length},${(await value(es)).length}`, await caret(es));
  await key('\n\n  a   b');
  check('a line break stays and the runs after it close up', (await value(es)).includes('three\n\n a b') || (await value(es)).includes('three\n\na b'),
    JSON.stringify(await value(es)));
  // a real paste, through the clipboard
  await p.cdp('Browser.grantPermissions', { permissions: ['clipboardReadWrite', 'clipboardSanitizedWrite'] }).catch(() => {});
  const wrote = await p.evaluate(async () => { try { await navigator.clipboard.writeText('pasted    words   here'); return true; } catch (e) { return false; } });
  if (wrote) {
    await clear(es);
    await p.cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: 'v', code: 'KeyV', windowsVirtualKeyCode: 86, modifiers: 4, commands: ['paste'] });
    await p.cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'v', code: 'KeyV', windowsVirtualKeyCode: 86, modifiers: 4 });
    await wait('the paste', (q) => document.querySelector(q).value.length > 0, es);
    check('a paste closes up its runs of spaces', (await value(es)) === 'pasted words here', await value(es));
  }

  // saved: the statement is written with one space between words
  await clear(es);
  await type('Saved   with  gaps');
  await p.evaluate(() => document.querySelector('.pair-es').blur());
  await wait('the save to rest', () => !(window.S && S.saving) && document.querySelector('.pair-es').value === 'Saved with gaps');
  check('what is saved is held with one space between words', (await value(es)) === 'Saved with gaps', await value(es));

  // an interviewer's note
  const noted = await p.evaluate(() => !!document.getElementById('note'));
  check('the statements screen has the interviewer note box', noted, noted);
  if (noted) {
    await show('#note');
    await focus('#note');
    await clear('#note');
    await type('A  note   typed');
    check('typing two spaces in a note gives one', (await value('#note')) === 'A note typed', await value('#note'));
  }

  // Find keeps what is typed
  await show('#find-text'); await clear('#find-text');
  await type('a  b');
  check('Find keeps a double space as typed', (await value('#find-text')) === 'a  b', await value('#find-text'));
  await p.evaluate((book) => openThemes(book, 'library', 'Rowan', { board: 'v1' }), bookPath);
  await wait('the PETs board', () => TH.live && TH.v?.groups.some((g) => g.id === 'g1'));
  const before = await p.evaluate(() => {
    const g = thGroup(TH.v, 'g1');
    return [g.label, g.description, g.note, thSticky(TH.v, 'n77').text];
  });
  check('the page starts with the old spacing available to edit', before.join('|') === 'Spacing  here|Old  description|Old  note|A  sticky note', before);
  await p.evaluate(async () => {
    thFace('canvas');
    thTitleOpen('g1');
    TH.editing.input.value = 'Spacing here';
    TH.editing.desc.value = 'Old description';
    thTitleDone(true);
    thNoteOpen('g1');
    document.getElementById('th-gnote').value = 'Old note';
    thNoteDone(true);
    thStickyEditOpen('n77');
    TH.stickyEdit.box.value = 'A sticky note';
    thStickyEditDone(true);
    await thSave();
  });
  out.finished = true;
} catch (err) {
  out.step = String(err && err.message || err);
}
await G.finish(browser);
