import argparse, glob, subprocess, os, sys, re, tempfile, shutil, time

parser = argparse.ArgumentParser()

parser.add_argument('--browser',
                    help='Specifies the browser executable to run the tests in.')
parser.add_argument('--bigint', action='store_true',
                    help='If true, runs test suite in Emscripten -sWASM_BIGINT mode.')
parser.add_argument('--wasm4gb', action='store_true',
                    help='If true, runs test suite in 4GB Wasm mode.')
parser.add_argument('--wasm64', action='store_true',
                    help='If true, runs test suite in 64-bit Wasm mode. This implies -sWASM_BIGINT mode.')
parser.add_argument('--sanitize', action='store_true',
                    help='If true, runs with LLVM/Clang sanitizers enabled.')
parser.add_argument('tests_to_run',nargs='*')

options = parser.parse_args(sys.argv[1:])

repo_dir = os.path.dirname(os.path.abspath(__file__))

# Print the git revision being tested, to make it easy to double check in CI logs which code was run.
try:
  git_rev = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo_dir, stderr=subprocess.DEVNULL, text=True).strip()
  git_dirty = subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=repo_dir, stderr=subprocess.DEVNULL, text=True).strip()
  print(f'wasm_webgpu git revision: {git_rev}' + (' (with uncommitted local changes)' if git_dirty else ''))
except Exception as e:
  print(f'wasm_webgpu git revision: unknown ({e})')

test_dir = os.path.join(repo_dir, 'out')

if not os.path.exists(test_dir):
    os.makedirs(test_dir)

modes = [
 ['-O0', '-sASSERTIONS=1', '-jsDWEBGPU_DEBUG=1'],
 ['-O3', '--profiling-funcs'],
 ['-Oz', '--closure', '1', '--closure-args=--externs=lib/webgpu-closure-externs.js', '--profiling-funcs'],
]

# Uncomment for quick testing in one mode.
#modes = [['-O3', '-g2']]

def contains_substring(s, arr):
  for sub in arr:
    if sub in s:
      return True

tests = list(glob.glob('test/*.cpp'))
if len(options.tests_to_run) > 0:
  tests = list(filter(lambda t: contains_substring(t, options.tests_to_run), tests))

output_file = os.path.join(test_dir, 'test.html')

cmd = ['em++', 'lib/lib_webgpu.cpp', '-o', output_file, '-Ilib/', '--js-library', 'lib/lib_webgpu.js', '--emrun', '--pre-js', 'test/emrun_close_reports_exit.js', '-profiling-funcs', '-Wno-experimental']

if options.wasm64 and options.wasm4gb:
  raise Exception('Testing --wasm64 and --wasm4gb are mutually exclusive!')

if options.sanitize:
  cmd += ['-fsanitize=address', '-fsanitize=undefined']
if options.wasm64:
  cmd += ['-sMEMORY64']
  if not options.sanitize:
    cmd += ['-sINITIAL_MEMORY=4300MB', '-sGLOBAL_BASE=4GB']
elif options.wasm4gb:
  if not options.sanitize:
    cmd += ['-sINITIAL_MEMORY=2300MB', '-sGLOBAL_BASE=2GB']
elif options.bigint:
  cmd += ['-sWASM_BIGINT']

failures = []
passes = 0

chrome_profile_dir = None
if options.browser and 'chrome' in options.browser.lower():
  chrome_profile_dir = os.path.join(tempfile.gettempdir(), 'wasm_webgpu_test_chrome_profile')

def kill_firefox():
  try:
    subprocess.check_call(['taskkill', '/f', '/t', '/im', 'firefox.exe'], timeout=15, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
  except:
    pass

def num_firefox_processes():
  procs = subprocess.check_output(["tasklist","/FI","IMAGENAME eq firefox.exe", '/fo', 'csv']).decode("ascii","ignore")
  return len(procs.splitlines()[1:])

def wait_firefox_quit():
  for i in range(50):
    if num_firefox_processes() == 0:
      return
    time.sleep(0.3)
  raise TimeoutError("Firefox took too long to quit.")

for m in modes:
  for t in tests:
    print('')
    run = cmd + m + [t]
    flags = re.findall(r"// flags: (.*)", open(t, 'r').read())
    if len(flags) > 0:
      for f in flags:
        run += f.split(' ')
    if 'firefox' in options.browser:
      run += ['-sMIN_FIREFOX_VERSION=152']

    print(' '.join(run))
    try:
      subprocess.check_call(run)
      # Let emrun enforce the test timeout itself, so that on a hung test (e.g. one that
      # aborts before calling window.close()) it shuts down its web server and kills the
      # browser. Otherwise the stale emrun server would keep holding the port, and steal
      # the communication of all subsequent test runs, making them all time out.
      browser_cmd = ['emrun', '--safe-firefox-profile', '--kill_start', '--kill_exit',
                     '--timeout=15', '--timeout_returncode=1']
      if options.browser: browser_cmd += ['--browser', options.browser]
      if chrome_profile_dir:
        # Prevent Chrome from throttling/pausing the page when it thinks the window is occluded
        # or in the background (e.g. on a CI bot with a locked or non-interactive desktop).
        # Otherwise requestAnimationFrame never fires, and img.decode() and video playback stall.
        chrome_args = '--disable-features=CalculateNativeWinOcclusion,MediaRouter,DialMediaRouteProvider --disable-backgrounding-occluded-windows --disable-background-timer-throttling --disable-renderer-backgrounding'
        # On macOS, do not read the key for encrypting cookies from the user's keychain. With a
        # fresh profile, Chrome would otherwise pop up a modal macOS prompt asking for permission to
        # access "Chromium Safe Storage" in the keychain, and hang without loading any pages until
        # it is answered. MediaRouter/DialMediaRouteProvider are disabled above so that Chrome does
        # not search the local network for Cast devices, which can pop up a macOS prompt
        # "Allow Google Chrome for Testing to find devices on local networks?".
        # (These flags match the ones used by Emscripten's own browser test harness.)
        chrome_args += ' --use-mock-keychain --password-store=basic'
        # Launch every test in a fresh, empty Chrome profile. Otherwise Chrome uses the user's
        # default profile, and if any Chrome instance with that profile is still running (e.g. one
        # left over from an earlier run, which emrun --kill_start/--kill_exit fail to kill on macOS,
        # since there the process is named 'Google Chrome for Testing'), the newly launched Chrome
        # just hands the URL over to that old instance and quits. Then the test runs in whatever
        # state that old instance is in, and emrun cannot kill it after the test either.
        shutil.rmtree(chrome_profile_dir, ignore_errors=True)
        os.makedirs(chrome_profile_dir)
        chrome_args += f' --user-data-dir="{chrome_profile_dir}"'
        browser_cmd += [f'--browser_args={chrome_args}']
      browser_cmd += [output_file]
      print(str(browser_cmd))
      proc = subprocess.Popen(browser_cmd)
      try:
        # Backstop timeout in case emrun itself hangs.
        returncode = proc.wait(timeout=60)
      except subprocess.TimeoutExpired:
        # On Windows, 'emrun' is an .exe launcher that spawns Python, so kill the whole
        # process tree, not just the launcher.
        if os.name == 'nt':
          subprocess.call(['taskkill', '/F', '/T', '/PID', str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
          proc.kill()
        proc.wait()
        raise
      if returncode != 0:
        raise subprocess.CalledProcessError(returncode, browser_cmd)
# Test code logic for interactive test debugging
#      wait_firefox_quit()

      passes += 1
#      shutil.move(t, os.path.join('ok', t))

    except Exception as e:
#      kill_firefox()
      print(str(e))
      failures += [run]

for f in failures:
  cmd = ' '.join(f)
  print(f'FAIL: {cmd}')
print('')
print(f'{passes}/{passes+len(failures)} tests passed.')

