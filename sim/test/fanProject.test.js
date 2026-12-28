// The game says where everybody sees it that BART did not make it, names its maker, and its page carries no mark of
// BART's.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const part = (start, end) => page.slice(page.indexOf(start), page.indexOf(end, page.indexOf(start)));

const MAKER = /<a[^>]*href="https:\/\/eddyzow\.net" target="_blank" rel="noopener"[^>]*>(An )?@eddyzow( project)?<\/a>/;

test('the title, the credits and the phone page say BART has no part in it, the title under its maker', () => {
  for (const [start, end] of [['<section id="title"', '</section>'], ['<section id="credits"', '</section>'], ['<main id="phone"', '</main>']]) {
    assert.match(part(start, end), /not affiliated with, (endorsed by, or connected to BART|sponsored by, or endorsed by the San Francisco Bay Area Rapid Transit District)/i, start);
    assert.doesNotMatch(part(start, end).match(/<h1[\s\S]*?<\/h1>/)?.[0] ?? '', /affiliated/i, start);
  }
  assert.match(part('<section class="hero"', '</section>'), /Not affiliated with, endorsed by/, 'on the first screen of the phone page');
  assert.match(part('<div class="maker-corner">', '</div>'), /All BART trademarks remain the property of San Francisco Bay Area Rapid Transit District\./);
});

test('the name is "bart" in blue and "sim" in white wherever it stands, as type', () => {
  assert.match(part('<section id="title"', '</section>'), /<h1 class="brand"><span class="brand-bart">bart<\/span>sim</);
  assert.match(part('<main id="phone"', '</main>'), /<h1><span class="brand-bart">bart<\/span>sim</);
  assert.match(part('<section id="credits"', '</section>'), /<span class="brand-bart">bart<\/span>sim/);
  const css = readFileSync(new URL('../src/ui/mainMenu.css', import.meta.url), 'utf8');
  assert.match(css, /\.brand-bart \{\s*color: var\(--line-blue\);/);
  assert.match(page, /#phone \.brand-bart \{ color: #0099cc; \}/);
});

test('@eddyzow is named, linked to eddyzow.net in a new tab: top right of the start screen, the credits and the phone page', () => {
  assert.match(part('<section id="title"', '</section>'), /<a class="maker" href="https:\/\/eddyzow\.net" target="_blank" rel="noopener">An <strong>@eddyzow<\/strong> project<\/a>/);
  assert.match(part('<section id="credits"', '</section>'), MAKER);
  assert.match(part('<main id="phone"', '</main>'), MAKER);
});

test('the credit at the top right stands on a panel, so it reads over a bright film', () => {
  const css = readFileSync(new URL('../src/ui/mainMenu.css', import.meta.url), 'utf8');
  const maker = css.slice(css.indexOf('.maker {'), css.indexOf('}', css.indexOf('.maker {')));
  assert.match(maker, /background: #00749c/);
  assert.match(maker, /color: #fff/);
});
