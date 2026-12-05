/**
 * 3aks.me — low-power mode for Chromebooks and other modest machines.
 *
 * Loaded in <head> before the page paints. Adds `low-power` to <html> when:
 *  - the device looks modest (4 or fewer CPU cores, 4 GB RAM or less, Data Saver on,
 *    or the user asked for reduced transparency), or
 *  - the first seconds after load show frames regularly missing the 60 fps budget.
 * In low-power mode style.css swaps glass blur for solid fills and drops the blur-up
 * reveal, and shaders.js renders the background gradient at a small fraction of the
 * pixels (it is soft, so it looks the same). If frames still miss, the gradient freezes.
 * Add ?quality=high or ?quality=low to the URL to force a mode (remembered per browser).
 */
(function () {
  var root = document.documentElement;
  var KEY = 'perf.quality';
  var forced = null;
  try {
    var q = new URLSearchParams(location.search).get('quality');
    if (q === 'high' || q === 'low') localStorage.setItem(KEY, q);
    forced = localStorage.getItem(KEY);
  } catch (e) { /* private mode: no override */ }

  var nav = navigator;
  var conn = nav.connection || {};
  var mq = function (q) { return !!(window.matchMedia && matchMedia(q).matches); };
  // Phones: core counts say little (cheap Android phones have 8 slow cores, and Safari
  // does not report real numbers), so judge them by memory and by measured frames instead
  var touch = mq('(pointer: coarse)');
  if (touch) root.classList.add('touch');
  var modest = (touch ? (nav.deviceMemory || 8) <= 3 : (nav.hardwareConcurrency || 8) <= 4 || (nav.deviceMemory || 8) <= 4) ||
    conn.saveData === true ||
    mq('(prefers-reduced-transparency: reduce)');

  function setLow(level) {
    if (forced === 'high') return;
    root.classList.add('low-power');
    window.__perfLevel = level; // 1: cheaper effects, 2: also freeze the background gradient
    window.dispatchEvent(new CustomEvent('perf:low', { detail: level }));
  }

  window.__perfLevel = 0;
  if (forced === 'low' || (modest && forced !== 'high')) setLow(1);
  if (forced) return; // a forced mode skips the frame check

  // Watch ~2 s of frames once the page has loaded; a busy device misses many of them
  function watchFrames(onDone) {
    var last = 0, frames = 0, slow = 0;
    function tick(now) {
      if (document.hidden) return; // a hidden tab is throttled on purpose: say nothing
      if (last) {
        frames++;
        if (now - last > 30) slow++; // missed the 60 fps budget by about a frame or more
      }
      last = now;
      if (frames < 120) requestAnimationFrame(tick);
      else onDone(slow / frames);
    }
    requestAnimationFrame(tick);
  }

  window.addEventListener('load', function () {
    setTimeout(function () {
      watchFrames(function (slowShare) {
        if (slowShare < 0.25) return;
        if (window.__perfLevel === 0) {
          setLow(1);
          // Re-check with the cheaper effects on; if it is still struggling, freeze the gradient
          setTimeout(function () {
            watchFrames(function (again) { if (again >= 0.25) setLow(2); });
          }, 500);
        } else {
          setLow(2);
        }
      });
    }, 800); // let the reveal and shader fade-in start first
  });
})();
