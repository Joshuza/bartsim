// Reads and paints one sky away from the page's own thread (skyPhoto.js asks and closes it after). Gets { file, tint },
// answers { images } or, when the file cannot be read, { error }.
import { readSky } from './skyPhoto.js';

self.onmessage = ({ data: { file, tint } }) => {
  try {
    const images = readSky(file, tint);
    self.postMessage({ images }, Object.values(images).map((image) => image.data.buffer));
  } catch (error) {
    self.postMessage({ error: String(error) });
  }
};
