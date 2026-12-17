// The same Put back fixtures as the agent's area 495 checks, through the actual canvas action.
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';

const [, , url, book, card] = process.argv;
const out = {};
const G = guards(out, { whole: 90000 });
const browser = await G.within(launch(), 'opening Chrome', 45000).catch((err) => G.hang(err.message));
try {
  const page = G.guarded(await G.within(browser.newPage({ width: 1280, height: 900 }), 'opening a page'));
  await page.goto(url);
  await page.waitVisible('#hp-list .pcard');
  const putBack = (label, obstacle, sticky) => page.evaluate(({ label, obstacle, sticky }) => {
    thFace('canvas');
    const positions = () => {
      const view = thUnshifted(TH.v);
      const g = view.groups.find((group) => group.id === label);
      const other = sticky ? view.stickies.find((note) => note.id === obstacle) : view.cards[obstacle];
      return { label: [g.x, g.y], obstacle: [other.x, other.y], aside: g.aside === true };
    };
    const before = positions();
    if (!before.aside) throw new Error(`The fixture has no set-aside label ${label}`);
    thAsideReturn([], [label]);
    return { before, after: positions() };
  }, { label, obstacle, sticky });

  await page.evaluate((path) => openThemes(path, 'library', 'Juno'), book);
  out.pets = await putBack('g2', card, false);
  await page.evaluate(() => thSave());
  await page.evaluate((path) => openGets(path), book);
  out.gets = await putBack('G3', 'n1', true);
} catch (err) {
  await G.hang(err.message);
}
await G.finish(browser);
