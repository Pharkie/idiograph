// Screens: apps/idiograph/static/themes.js, apps/idiograph/static/themes.css, apps/idiograph/static/i18n/en/themes.json, demo/Juno/
// Follow Juno's "The dog's joy worth the worry" into the same sub-PET and PET
// as in demo/pristine/Working/Juno - EN & ES.themes.json.
import { home, openParticipant, label } from './app.mjs';

const worry = 'Initial:21:0';
const others = ['Initial:29:0', 'Initial:27:0', 'Initial:31:0'];
const closeness = 'A wordless closeness, proved by what it costs her';
const caught = '“Caught” going soft for the dog she said no to';

async function card(h, key) {
  const box = await h.box(`#th-world .th-card[data-key="${key}"]`);
  if (!box) throw new Error(`Missing canvas statement ${key}`);
  return box;
}

export async function setup(h) {
  await home(h);
  await openParticipant(h, 'Juno', 'pets');
  await h.clickOn('#th-board', { ms: 10 });
  await h.clickOn('#th-vmenu [data-vop="new"]', { ms: 100 });
  await h.visible('#th-vedit-name');
  await h.key('Enter');
  await h.visible('#th-vmenu [data-vop="edit"]');
  await h.key('Escape');
  await h.sleep(500);

  // New board starts with every statement loose. Pan to include a clear
  // patch to the left of the pile, then move the four real cards into shot.
  const scene = await h.eval((keys) => {
    const v = TH.v;
    const cards = Object.keys(v.cards);
    if (v.groups.length || cards.some((key) => !TH.els.cards[key]) || keys.some((key) => !v.cards[key])) {
      throw new Error('Expected Juno’s new board with all statements loose');
    }
    if (v.cards[keys[0]].text !== "The dog's joy worth the worry") throw new Error('Expected Juno’s 07:11 statement');
    const pile = thUnion(thUsedBoxes(false));
    const shot = { x: pile.x - 1400, y: pile.y, w: 920, h: 480 };
    const area = thUnion([pile, shot]);
    thFitTo({ x: area.x - 180, y: area.y - 180, w: area.w + 360, h: area.h + 360 });
    return shot;
  }, [worry, ...others]);
  // Leave a fourth place open at the bottom right of the group.
  for (const [key, x, y] of [[worry, 60, 240], [others[0], 440, 190], [others[1], 660, 190], [others[2], 440, 325]]) {
    const source = await card(h, key);
    const to = await h.eval(([wx, wy]) => {
      const r = document.getElementById('th-stage').getBoundingClientRect();
      return { x: r.left + TH.view.x + wx * TH.view.z, y: r.top + TH.view.y + wy * TH.view.z };
    }, [scene.x + x, scene.y + y]);
    await h.place(source.cx, source.cy);
    await h.drag(to.x + source.w / 2, to.y + source.h / 2, { ms: 400, settle: 120 });
    await h.sleep(350);
  }
  await h.eval((box) => thFitTo(box), scene);
  await h.key('Escape');
  const start = await card(h, worry);
  await h.place(start.cx, start.y - 40);
  await h.sleep(1200);
}

async function group(h, name) {
  await h.clickOn('#th-group', { ms: 650 });
  await h.visible('#th-world .th-title-edit');
  await h.type(name, { cps: 22 });
  await h.sleep(240);
  await h.key('Enter');
  await h.sleep(700);
}

export async function act(h) {
  await h.sleep(600);
  const [first, second, third] = await Promise.all(others.map((key) => card(h, key)));
  await h.move(first.x - 22, first.y - 22, 700);
  await h.drag(second.x + second.w + 16, third.y + third.h + 16, { ms: 950 });
  await h.sleep(300);
  await group(h, closeness);

  const loose = await card(h, worry);
  const across = await card(h, others[1]);
  const below = await card(h, others[2]);
  await h.move(loose.cx, loose.cy, 850);
  await h.sleep(500);
  await h.drag(across.cx, below.cy, { ms: 1400, settle: 300 });
  await h.sleep(650);
  const joined = await h.eval(([name, keys]) => {
    const g = TH.v.groups.find((group) => group.label === name);
    return g && g.members.length === keys.length && keys.every((key) => g.members.includes(key));
  }, [closeness, [...others, worry]]);
  if (!joined) throw new Error(`${worry} did not join the three statements in “${closeness}”`);

  const sub = await label(h, closeness);
  await h.click(sub.cx, sub.cy, { ms: 700 });
  await h.sleep(250);
  await group(h, caught);
  const nested = await h.eval(([child, parent]) => {
    const sub = TH.v.groups.find((g) => g.label === child);
    return sub && TH.v.groups.some((g) => g.label === parent && g.members.includes(sub.id));
  }, [closeness, caught]);
  if (!nested) throw new Error('The sub-PET did not reach its parent PET');
  await h.key('Escape');
  await h.move(loose.cx, loose.cy, 700);
  await h.sleep(1000);
}
