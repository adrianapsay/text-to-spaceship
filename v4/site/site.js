// Text-to-Spaceship front page. Small and optional: the page reads the same without it.
(function () {
  'use strict';
  var cfg = window.T2S_SITE || {};
  document.documentElement.classList.add('js');

  // The demo video comes from the one constant at the top of index.html.
  var video = document.getElementById('demo-video');
  if (video && cfg.demoVideo) {
    var src = document.createElement('source');
    src.src = cfg.demoVideo;
    src.type = /\.mp4$/i.test(cfg.demoVideo) ? 'video/mp4' : 'video/webm';
    video.insertBefore(src, video.firstChild);
    if (cfg.demoPoster) video.poster = cfg.demoPoster;
    var fallback = video.querySelector('a');
    if (fallback) fallback.href = cfg.demoVideo;
  }

  // Hero tags come in once, one after another (CSS holds the timing and skips it under reduced motion).
  var hero = document.querySelector('.fig-hero');
  if (hero) {
    var show = function () { hero.classList.add('in'); };
    var img = hero.querySelector('.fig-img');
    if (img && !img.complete) { img.addEventListener('load', show); img.addEventListener('error', show); } else { show(); }
    setTimeout(show, 1500);
  }

  // Copy the quickstart lines without their line numbers.
  var btn = document.querySelector('[data-copy]');
  if (btn) {
    btn.addEventListener('click', function () {
      var pre = document.getElementById(btn.getAttribute('data-copy'));
      if (!pre) return;
      // One line per .ln, without its line number.
      var text = Array.prototype.map.call(pre.querySelectorAll('.ln'), function (ln) {
        var c = ln.cloneNode(true); var n = c.querySelector('.c-n'); if (n) n.remove();
        return c.textContent;
      }).join('\n') + '\n';
      var label = btn.textContent;
      var done = function (ok) {
        btn.textContent = ok ? 'Copied' : 'Select the lines to copy them';
        setTimeout(function () { btn.textContent = label; }, 1800);
      };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(false); });
      } else {
        // Opened from disk the page is not a secure context, so fall back to a selection copy.
        var ta = document.createElement('textarea');
        ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select();
        var ok = false;
        try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
        document.body.removeChild(ta);
        done(ok);
      }
    });
  }
})();
