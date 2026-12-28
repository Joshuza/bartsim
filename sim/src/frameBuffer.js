// The kind of buffer the scene is drawn into: made here for the frame itself (grade.js) and for the one that readies
// models out of sight (scene.js), so that the two are always alike.
import { DepthTexture, FloatType, HalfFloatType, WebGLRenderTarget } from 'three';

/** The depth goes into a texture too, for the occlusion pass (with multisampling, three.js resolves it). */
export const frameBuffer = (samples) => new WebGLRenderTarget(1, 1, { type: HalfFloatType, samples, depthTexture: new DepthTexture(1, 1, FloatType) });
