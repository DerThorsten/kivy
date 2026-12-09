"""Tests of the browser build, run with pytester (python in the browser)."""
import os

os.environ["KIVY_NO_ARGS"] = "1"
os.environ["KIVY_NO_CONFIG"] = "1"
os.environ["KIVY_NO_FILELOG"] = "1"


def test_import():
    import kivy
    from kivy.utils import platform

    assert platform == "emscripten"
    assert kivy.setupconfig.USE_SDL3
    assert kivy.setupconfig.USE_OPENGL_ES2


def test_extensions():
    import kivy.core.window._window_sdl3  # noqa: F401
    import kivy.core.text._text_sdl3  # noqa: F401
    import kivy.core.image._img_sdl3  # noqa: F401
    import kivy.core.audio_output.audio_sdl3  # noqa: F401
    import kivy.graphics.cgl_backend.cgl_gl  # noqa: F401


def test_window():
    import pyjs

    if not pyjs.js.Reflect.has(pyjs.js.globalThis, "document"):
        print("skip test_window: no document (worker)")
        return
    canvas = pyjs.js.document.createElement("canvas")
    canvas.id = "canvas"
    pyjs.js.document.body.appendChild(canvas)
    pyjs.set_canvas(canvas)

    from kivy.base import EventLoop, runTouchApp, stopTouchApp
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.button import Button
    from kivy.uix.image import Image
    from kivy.uix.label import Label

    root = BoxLayout()
    root.add_widget(Label(text="hello"))
    root.add_widget(Button(text="world"))
    root.add_widget(Image(source="data/logo/kivy-icon-64.png"))
    # embedded: the frames are driven by hand, no main loop
    runTouchApp(root, embedded=True)
    for _ in range(3):
        EventLoop.idle()
        EventLoop.window.mainloop()
    assert EventLoop.window.width > 0
    stopTouchApp()
