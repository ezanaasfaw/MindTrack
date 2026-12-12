/* MindTrack front-end helpers (no dependencies).
   - applies the saved light/dark theme before first paint (this file is loaded in <head>)
   - tells the server the visitor's time zone so "today" is correct everywhere
   - confirm dialogs for destructive forms, show/hide password, toast clean-up */
(function () {
  var root = document.documentElement;
  var saved = null;
  try { saved = localStorage.getItem('mt-theme'); } catch (e) {}
  var dark = saved ? saved === 'dark' : !!(window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches);
  root.setAttribute('data-theme', dark ? 'dark' : 'light');

  try {
    var zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (zone) document.cookie = 'tz=' + encodeURIComponent(zone) + '; Path=/; Max-Age=31536000; SameSite=Lax';
  } catch (e) {}

  document.addEventListener('click', function (event) {
    var toggle = event.target.closest('[data-theme-toggle]');
    if (toggle) {
      var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('mt-theme', next); } catch (e) {}
    }
    var eye = event.target.closest('[data-toggle-password]');
    if (eye) {
      var input = eye.parentNode.querySelector('input');
      var show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      eye.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    }
  });

  document.addEventListener('submit', function (event) {
    var message = event.target.getAttribute('data-confirm');
    if (message && !window.confirm(message)) event.preventDefault();
  });

  document.addEventListener('DOMContentLoaded', function () {
    var toast = document.querySelector('.toast');
    if (toast) setTimeout(function () { toast.remove(); }, 4800);
  });
})();
