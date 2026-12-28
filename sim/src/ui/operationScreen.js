// Who drives: Manual, Semi or Auto, asked on the first visit beside the graphics quality (qualityScreen.js).
// Semi is marked and selected. The answer is the setting "Who drives at the start" (settings.js); T switches
// under way.
export const RECOMMENDED = 'semi';
export const CHOICES = [
  ['manual', { name: 'Manual', about: 'You drive the train and open and close the doors.' }],
  ['semi', { name: 'Semi', about: 'The train drives itself and opens the doors. You close them.' }],
  ['auto', { name: 'Auto', about: 'The train does both. You watch the ride.' }],
];
