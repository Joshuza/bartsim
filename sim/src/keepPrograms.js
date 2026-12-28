// three.js frees a shader program when the last material using it goes, so a station unloaded behind
// the train took its programs along and the next station of the same kind built them again, in a long
// frame. One user more for every program, the first time it is seen, keeps each one built for
// the whole ride. A program is a few kilobytes on the GPU, and the line needs a few hundred.

/**
 * @param {() => Array<{ usedTimes: number }>} programsOf the renderer's list, renderer.info.programs (a new list after a lost context)
 * @returns {() => void} call once a frame, after drawing
 */
export function createProgramKeeper(programsOf) {
  let list = null;
  let kept = 0; // the programs before this place in the list have their extra user already
  return function keepPrograms() {
    const programs = programsOf();
    if (programs !== list) [list, kept] = [programs, 0];
    for (; kept < programs.length; kept++) programs[kept].usedTimes++;
  };
}
