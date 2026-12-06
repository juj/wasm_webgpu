// Most tests are built with -sEXIT_RUNTIME=0, and finish by calling window.close(). With
// EXIT_RUNTIME=0 the page does not report an exit code to emrun, so emrun can only see that
// the test finished when the browser process quits. On macOS, browsers keep running after
// their last window has closed, and Safari is launched detached from emrun, so every such
// test would run into the emrun timeout. Report a successful exit to emrun right before the
// window closes, so that emrun finishes the test (and kills the browser with --kill_exit).
// A failing test aborts before reaching window.close(), so it still fails by timing out.
if (globalThis.window && (document.URL.includes('localhost') || document.URL.includes(':6931/'))) {
  const origClose = window.close.bind(window);
  let reported = false;
  window.close = () => {
    if (!reported) {
      reported = true;
      try {
        const http = new XMLHttpRequest();
        // Synchronous, so that emrun has received the exit code before the window closes.
        http.open('POST', 'stdio.html', false);
        http.send('^exit^0');
      } catch (e) {}
    }
    origClose();
  };
}
