/**
 * 3aks.me — WebGL backgrounds powered by Paper Shaders
 * https://github.com/paper-design/shaders
 *
 * Usage: <div data-shader="mesh" data-colors="#000,#ff7a1a,..."></div>
 * The canvas fills the element. Falls back to the element's CSS background
 * when WebGL or the CDN is unavailable.
 * Paper Shaders already pauses a canvas that is off screen or in a hidden tab.
 * perf.js decides the quality level; this file follows it.
 */
import {
  ShaderMount,
  meshGradientFragmentShader,
  getShaderColorFromString,
  ShaderFitOptions
} from 'https://cdn.jsdelivr.net/npm/@paper-design/shaders@0.0.81/dist/index.js';

const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const isSmallScreen = window.matchMedia('(max-width: 720px)').matches;
const mounts = [];

// The gradient is soft, so it can render at a fraction of the screen's pixels and be
// stretched without visible loss. Grain is the only fine detail, so low power drops it.
function pixelBudget(level) {
  if (level >= 1) return { minPixelRatio: 0.5, maxPixelCount: 480 * 270 };
  // Phone screens are 2-3x dense; a soft gradient does not need that, so cap near 1 pixel per CSS pixel
  return isSmallScreen
    ? { minPixelRatio: 1, maxPixelCount: 720 * 400 }
    : { minPixelRatio: 1, maxPixelCount: 1600 * 900 };
}

function mountMesh(el) {
  const colors = (el.dataset.colors || '#000000,#1d4ed8,#ff7a1a,#0b1020').split(',');
  const level = window.__perfLevel || 0;
  const speed = prefersReduced || level >= 2 ? 0 : parseFloat(el.dataset.speed || '0.25');
  const grain = parseFloat(el.dataset.grain || '0.12');

  const uniforms = {
    u_colors: colors.map(getShaderColorFromString),
    u_colorsCount: colors.length,
    u_distortion: parseFloat(el.dataset.distortion || '0.8'),
    u_swirl: parseFloat(el.dataset.swirl || '0.35'),
    u_grainMixer: 0,
    u_grainOverlay: level >= 1 ? 0 : grain,
    u_fit: ShaderFitOptions.cover,
    u_rotation: 0,
    u_scale: 1,
    u_offsetX: 0,
    u_offsetY: 0,
    u_originX: 0.5,
    u_originY: 0.5,
    u_worldWidth: 0,
    u_worldHeight: 0
  };

  const { minPixelRatio, maxPixelCount } = pixelBudget(level);
  // Start part-way in so a paused (reduced motion) frame still looks composed
  const mount = new ShaderMount(el, meshGradientFragmentShader, uniforms, undefined, speed, 4000, minPixelRatio, maxPixelCount);
  el.classList.add('shader-ready');
  mounts.push({ mount, el, grain });
}

document.querySelectorAll('[data-shader="mesh"]').forEach((el) => {
  try {
    mountMesh(el);
  } catch (err) {
    // WebGL unavailable: the CSS gradient on the element stays visible
    console.warn('Shader unavailable, using CSS fallback', err);
  }
});

// perf.js can lower the quality after load, when frames are measured as slow
window.addEventListener('perf:low', (e) => {
  const level = e.detail;
  const { minPixelRatio, maxPixelCount } = pixelBudget(level);
  mounts.forEach(({ mount }) => {
    mount.setMinPixelRatio(minPixelRatio);
    mount.setMaxPixelCount(maxPixelCount);
    mount.setUniforms({ u_grainOverlay: 0 });
    if (level >= 2) mount.setSpeed(0); // hold the current frame: still composed, no per-frame cost
  });
});
