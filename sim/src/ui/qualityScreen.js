// The first visit's questions, after Drive: the graphics quality and who drives, together on one
// screen. A click on a choice only selects it, Start goes on
// with both, and Back goes one step back, to Play. Each question is a row of three choices, with the one
// recommended marked. Selected is what the player already picked in Settings, or else the one recommended, so
// Start takes them. Beside them a picture of the game at the selected quality: the same spot at MacArthur drawn at each
// level, cut at the screen's own pixel density so the sharpness and shadows show as they are.
// Up and down go from row to row and to the buttons, left and right change
// the choice in a row, Enter goes on to the next question and then to Start, and Esc goes back. Settings has both after
// that. menus.js decides when it shows.
import { LEVELS } from '../qualityLevels.js';
import { PHONE_TEST } from '../phoneTest.js';
import { recommendQuality, thisMachine } from '../recommendQuality.js';
import { CHOICES, RECOMMENDED } from './operationScreen.js';
import { SETTINGS } from './settings.js';
import { make } from './dom.js';
import { assetUrl } from '../assetUrl.js';

const picture = (id) => assetUrl(`/ui/quality/${id}.jpg`);
// The levels offered here. Best stays in Settings: on a sharp screen it draws almost the same picture as High (2 grey
// levels in 255 on average), so beside it in pictures it only puzzled.
const OFFERED = ['performance', 'balanced', 'high'];
const offered = (id) => (OFFERED.includes(id) ? id : id === 'phone' ? 'performance' : 'high'); // Phone's picture is Light's
const MARK = PHONE_TEST ? 'Recommended for this phone' : 'Recommended for this computer';

/** The levels to ask with, and the one selected: the player's own from Settings, else the one recommended. Best takes the place of High. */
export function levelsAsked({ renderQuality }, best) {
  const picked = renderQuality === SETTINGS.renderQuality.default ? best : renderQuality; // Auto is what the game starts with, no pick
  if (picked === 'phone') return { ids: ['phone', ...OFFERED.slice(0, -1)], picked }; // the test version for phones
  return { ids: OFFERED.includes(picked) ? OFFERED : [...OFFERED.slice(0, -1), picked], picked };
}
const hiddenKey = (className, textContent) => make('kbd', { className, textContent, ariaHidden: 'true' });

/** One choice: a radio inside its plate, with its name, what it means, and the mark on the recommended one. */
function plate(name, [id, { name: title, about }], recommended, mark) {
  const radio = make('input', { type: 'radio', name, value: id, checked: recommended });
  const what = make('span', { className: 'quality-what' }, make('strong', { textContent: title }), make('span', { textContent: about }));
  if (recommended) what.firstChild.after(make('em', { textContent: mark }));
  return make('label', { className: 'first-plate' }, radio, what);
}

/** A question: its heading and its row of choices. */
function question(name, heading, choices, recommended, mark) {
  return make('fieldset', { className: 'first-pick' },
    make('legend', { textContent: heading }),
    make('div', { className: 'first-row' }, ...choices.map((choice) => plate(name, choice, choice[0] === recommended, mark))));
}

/**
 * Fill the screen. Its pictures are fetched only when it is first shown.
 * @param {{onStart(answers: {quality: string, operation: string}): void, onBack(): void, now(): object}} on
 *   onStart: Start was pressed, with the LEVELS id and the OPERATIONS id (operation.js) selected; onBack: Back; now: the settings
 * @returns {{best: string, shown(): void}} best is the level recommended for this computer; call shown() as it opens
 */
export function createQualityScreen({ onStart, onBack, now }) {
  const screen = document.getElementById('quality');
  const best = PHONE_TEST ? 'phone' : offered(recommendQuality(thisMachine()));
  const view = make('img', { className: 'quality-picture', alt: '' });
  const caption = make('figcaption');
  const showLevel = (id) => {
    const drawn = offered(id);
    view.src = picture(drawn);
    view.alt = `The game drawn at ${LEVELS[drawn].name}`;
    caption.textContent = `The game at ${LEVELS[drawn].name}. ${drawn === id ? 'Each level shows the same spot.' : `${LEVELS[id].name} looks almost the same.`}`;
  };
  const levels = question('first-quality', 'Graphics quality', OFFERED.map((id) => [id, LEVELS[id]]), best, MARK);
  const drivers = question('first-operation', 'Who drives?', CHOICES, RECOMMENDED, 'Recommended for a first trip');
  const back = make('button', { type: 'button', className: 'play-back' }, make('span', { textContent: '\u2039', ariaHidden: 'true' }), 'Back', hiddenKey('for-keys', 'Esc'), hiddenKey('for-pad', 'B'));
  const start = make('button', { type: 'button', className: 'drive first-start', textContent: 'Start' }, hiddenKey('for-keys', 'Enter'), hiddenKey('for-pad', 'A'));
  const picked = (name) => screen.querySelector(`input[name=${name}]:checked`).value;
  const select = (name, id) => (screen.querySelector(`input[name=${name}][value=${id}]`).checked = true);
  let seeded = '';
  /** Select what Settings has. What was selected here before Back stays, unless Settings changed since. */
  function seed() {
    const { operation } = now();
    const { ids, picked: level } = levelsAsked(now(), best);
    if (seeded === `${level} ${operation}`) return;
    seeded = `${level} ${operation}`;
    levels.lastChild.replaceChildren(...ids.map((id) => plate('first-quality', [id, LEVELS[id]], id === best, MARK)));
    select('first-quality', level);
    select('first-operation', operation);
  }
  levels.addEventListener('change', (event) => showLevel(event.target.value));
  back.addEventListener('click', onBack);
  start.addEventListener('click', () => onStart({ quality: picked('first-quality'), operation: picked('first-operation') }));
  // Enter on a choice goes on to the next question and then to Start: only Start's own press starts, so nobody
  // starts before seeing who drives. On Back it is Back's own press.
  screen.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' || event.target.type !== 'radio') return;
    event.preventDefault();
    const next = event.target.name === 'first-quality' ? screen.querySelector('input[name=first-operation]:checked') : start;
    next.focus({ preventScroll: true });
  });
  screen.append(
    make('div', { className: 'quality-sign' },
      make('div', { className: 'quality-top' }, back, make('h2', { id: 'quality-question', textContent: 'Your first trip' })),
      make('div', { className: 'quality-body' },
        make('figure', { className: 'quality-look' }, view, caption),
        make('div', { className: 'first-picks' }, levels, drivers)),
      make('div', { className: 'first-foot' },
        make('p', {}, 'You can change both later in Settings, and who drives with ', make('span', { className: 'for-keys', textContent: 'T' }), make('span', { className: 'for-pad', textContent: 'A' }), ' while driving. ',
          make('span', { className: 'for-keys', textContent: 'Use Up and Down to move between settings. Use Left and Right to change a choice.' })), start)),
  );
  return {
    best,
    shown() {
      for (const id of OFFERED) new Image().src = picture(id); // so moving between them shows each at once
      seed();
      showLevel(picked('first-quality'));
      screen.querySelector('input[name=first-quality]:checked').focus({ preventScroll: true });
    },
  };
}
