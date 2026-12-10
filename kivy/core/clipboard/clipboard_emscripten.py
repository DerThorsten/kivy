'''
Clipboard Emscripten: the clipboard of the browser page.

A copy from Kivy goes to the browser's clipboard (``navigator.clipboard``).
The browser hands out its clipboard only to a paste event of the page: a
paste (Ctrl+V) brings in the text that was copied outside Kivy.

.. versionadded:: 3.0.0
'''

__all__ = ('ClipboardEmscripten', )

from kivy.utils import platform
from kivy.core.clipboard import ClipboardBase

if platform != 'emscripten':
    raise SystemError('unsupported platform for emscripten clipboard')

from kivy.core.window._emscripten import clipboard_get, clipboard_put


class ClipboardEmscripten(ClipboardBase):

    def get(self, mimetype='text/plain'):
        return clipboard_get()

    def put(self, data=b'', mimetype='text/plain'):
        clipboard_put(data)

    def get_types(self):
        return ['text/plain']
