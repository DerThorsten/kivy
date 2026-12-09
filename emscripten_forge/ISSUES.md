# Kivy in the browser: issues and their state

Setup: emscripten-forge 6x (emscripten 6.0.8, python 3.14, no threads), pyjs 7
(SDL 3.4.2 from emscripten's `sdl3` port in the main module), Kivy master
(3.0.0.dev0) + branch `web`.

## Open, to report or fix upstream

### SDL3: `SDL_SetWindowIcon` throws on wasm64
- Symptom: `TypeError: Cannot mix BigInt and other types` when the window is
  created.
- Cause: the inline JS of SDL's emscripten backend computes
  `HEAPU8.subarray($0, $0+$1)`; on wasm64 the size `$1` arrives as a BigInt,
  the pointer `$0` as a number. (Read from the generated JS, SDL's C source
  not checked.)
- Proper fix: in SDL (`src/video/emscripten/SDL_emscriptenvideo.c`): cast the
  size to `int` at the call, or `Number($1)` in the JS. Then: SDL release ->
  emscripten port bump -> pyjs rebuild. Not checked whether newer SDL has it.
- Workaround: Kivy does not set the icon on emscripten
  (`kivy/core/window/window_sdl3.py`, `set_icon`). Side effect: the page keeps
  its own favicon, also on wasm32.

### wasm-ld: string merging loses a string on wasm64
- Symptom: `'LayoutLine' object has no attribute 'h'` when a label is drawn.
  Right after import the class has the properties `x`, `y`, `w` and one named
  `""`: the C string `"h"` of the extension `kivy.core.text.text_layout` is
  empty. wasm32 is fine.
- Cause: not reduced. Linking with `-Wl,-O0` (no string merging) fixes it, so
  it looks like a wasm-ld bug with merged strings in wasm64 side modules.
- Workaround: `-Wl,-O0` in `LDFLAGS` on wasm64 (recipe `build.sh`).
- To do: small reproducer, report to emscripten / LLVM. Other wasm64 packages
  may be affected without anybody noticing.

### emscripten's `sdl3` port is marked experimental
- A warning at build time. Nothing failed because of it, apart from the icon.

## Limits of the browser build (by design, no threads, no ASYNCIFY)

- `App.run()` / `runTouchApp()` return at once: the browser calls one frame
  per callback. Code after `run()` runs while the app is open.
- Nothing may block or sleep: the clock never sleeps, the pause loop
  (`app_willenterbackground`) is skipped.
- No threads: `Loader` / `AsyncImage`, `UrlRequest` do not work.
- No video, no camera.
- A worker has no `window` / canvas: importing `kivy.core.window` there
  crashes inside SDL. Kivy needs the main thread.
- No system fonts (`get_system_fonts_dir` returns nothing): only fonts that
  are shipped.

## Things that had to be right (fixed, easy to break again)

- Not a Kivy problem (pyjs 7 and Kivy both use SDL3), but a constraint for
  other packages: SDL2 and SDL3 export the same function names, so the
  runtime can carry only one. A side module built against SDL2 (pygame-ce)
  would bind to the runtime's SDL3 functions; it has to link its own SDL2
  with `-Wl,-Bsymbolic`.
- No SDL3 package: the satellites (SDL3_image / _ttf / _mixer, static) and
  Kivy only need SDL3's headers (`-sUSE_SDL=3`, `embuilder --pic build sdl3`);
  the functions are imported from the runtime. On wasm64 `-m64` must be in
  `EMCC_CFLAGS` so that the port is built for wasm64.
- GL: a GLES 3 (WebGL2) context and the `gl` backend (functions linked
  directly). NPOT textures must be reported as available
  (`opengl_utils.pyx`), else "NPOT texture support is not available".
- Kivy creates its window when `kivy.core.window` is imported: the canvas
  (`pyjs.set_canvas`) must exist before, else "Could not create webgl
  context". The recipe test tripped over this.
- Kivy 3.0 API: `activated` replaces `active` / `state` on CheckBox and
  ToggleButton (the demo app is 3.0 only).
- pixi's task shell has no `${VAR:+...}`: task arguments with
  `{% if %}` instead.

## Not tested yet

- Audio: WAV playback works (examples/audio, wasm32, a desktop browser).
  OGG, MP3, FLAC not tried.
- Real browsers other than headless Chromium; touch input; mobile.
- The desktop test suite of Kivy with the changes (they are all gated on the
  platform `emscripten`).
- The demo app's tabs other than "Widgets" (they load, not looked at).
- A Kivy app deployed on wasm64 (only the recipe test ran there).
