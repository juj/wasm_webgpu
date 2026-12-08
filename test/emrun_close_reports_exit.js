// Most tests are built with -sEXIT_RUNTIME=0, and finish by calling window.close(). With
// EXIT_RUNTIME=0 the page does not report an exit code to emrun, so emrun can only see that
// the test finished when the browser process quits. On macOS, browsers keep running after
// their last window has closed, and Safari is launched detached from emrun, so every such
// test would run into the emrun timeout. Report a successful exit to emrun right before the
// window closes, so that emrun finishes the test (and kills the browser with --kill_exit).
//
// Likewise when a test aborts (e.g. on a failed assert()), report a failing exit code right away
// instead of leaving the test to time out, and close the window. This also avoids leaving the
// failed test page open: Safari restores open windows on its next launch, and such a restored
// stale page would then run and report its results into the emrun server of a later test.
if (globalThis.window && (document.URL.includes('localhost') || document.URL.includes(':6931/'))) {
  const origClose = window.close.bind(window);
  let reported = false;
  const reportExit = (code) => {
    if (reported) return;
    reported = true;
    try {
      const http = new XMLHttpRequest();
      // Synchronous, so that emrun has received the exit code before the window closes.
      http.open('POST', 'stdio.html', false);
      http.send('^exit^' + code);
    } catch (e) {}
  };
  window.close = () => {
    reportExit(0);
    origClose();
  };
  Module['onAbort'] = () => {
    // Give the asynchronous stdout/stderr posts (including the abort message itself) a moment
    // to reach emrun before reporting the exit, since emrun stops logging after the exit.
    setTimeout(() => {
      reportExit(1);
      origClose();
    }, 500);
  };
}
