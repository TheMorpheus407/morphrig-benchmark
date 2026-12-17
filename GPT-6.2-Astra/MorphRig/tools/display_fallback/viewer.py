"""Present live Unreal viewport frames on a local X11/virtual display and forward input."""
import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

try:
    import tkinter as tk
except ModuleNotFoundError:
    version = '.'.join(str(v) for v in sys.version_info[:3])
    site = f"lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
    for candidate in Path('/nix/store').glob(f"*-python{sys.version_info.major}.{sys.version_info.minor}-tkinter-{version}/{site}"):
        sys.path.append(str(candidate))
    import tkinter as tk
from PIL import Image, ImageTk

ROOT = Path(__file__).resolve().parents[2]
KEYS = {
    'space':'SpaceBar', 'Return':'Enter', 'KP_Enter':'Enter', 'Escape':'Escape',
    'BackSpace':'BackSpace', 'Tab':'Tab', 'ISO_Left_Tab':'Tab',
    'Shift_L':'LeftShift', 'Shift_R':'RightShift', 'Control_L':'LeftControl',
    'Control_R':'RightControl', 'Alt_L':'LeftAlt', 'Alt_R':'RightAlt',
    'Prior':'PageUp', 'Next':'PageDown', 'bracketleft':'LeftBracket',
    'bracketright':'RightBracket', 'braceleft':'LeftBracket', 'braceright':'RightBracket',
    'minus':'Hyphen', 'underscore':'Hyphen', 'equal':'Equals', 'plus':'Equals',
    'comma':'Comma', 'period':'Period', 'slash':'Slash', 'grave':'Tilde',
    'apostrophe':'Apostrophe', 'quotedbl':'Apostrophe', 'semicolon':'Semicolon',
    'Right':'Right', 'Left':'Left', 'Up':'Up', 'Down':'Down', 'Delete':'Delete',
    'Home':'Home', 'End':'End', 'Insert':'Insert',
}
KEYS.update(zip('0123456789', ('Zero','One','Two','Three','Four','Five','Six','Seven','Eight','Nine')))
KEYS.update({f'F{i}':f'F{i}' for i in range(1,13)})

class View:
    def __init__(self, window, session, engine):
        self.window = window
        self.session = session
        self.engine = engine
        self.batch = 1
        self.events = []
        self.held = {}
        self.releases = {}
        self.quit_time = None
        self.stamp = None
        self.size = (0, 0)
        self.photo = None
        self.geometry = (0, 0, 1, 1)
        self.window.title('MorphRig — Operative Laboratory')
        self.window.geometry(f'{min(1280,window.winfo_screenwidth())}x{min(720,window.winfo_screenheight())}')
        self.canvas = tk.Canvas(window, background='#172126', highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.picture = self.canvas.create_image(0, 0, anchor='nw')
        self.wait_text = self.canvas.create_text(20, 20, anchor='nw', fill='white', text='Starting the Unreal viewport…')
        window.bind('<KeyPress>', self.press)
        window.bind('<KeyRelease>', self.release)
        window.bind('<FocusOut>', self.release_all)
        self.canvas.bind('<ButtonPress-1>', self.click)
        self.canvas.bind('<ButtonPress-3>', lambda _: self.events.append('down RightMouseButton'))
        self.canvas.bind('<ButtonRelease-3>', lambda _: self.events.append('up RightMouseButton'))
        window.protocol('WM_DELETE_WINDOW', self.close)
        window.after(100, self.canvas.focus_force)
        window.after(4, self.pump)

    def press(self, event):
        symbol = event.keysym
        key = KEYS.get(symbol)
        if key is None and len(symbol) == 1 and symbol.isascii() and symbol.isalpha():
            key = symbol.upper()
        if event.keycode in self.releases:
            callback, release_time = self.releases.pop(event.keycode)
            self.window.after_cancel(callback)
            if event.time != release_time:
                self.release_key(event.keycode)
        if key and event.keycode not in self.held:
            self.held[event.keycode] = key
            self.events.append('down ' + key)
        character = '_' if symbol == 'underscore' else event.char
        if len(character) == 1 and (character.isalnum() or character == '_'):
            self.events.append('char ' + str(ord(character)))
        return 'break'

    def release(self, event):
        code = event.keycode
        if code in self.held and code not in self.releases:
            # X key repeat can issue a release/press pair at the same timestamp.
            callback = self.window.after_idle(lambda: self.release_key(code))
            self.releases[code] = callback, event.time
        return 'break'

    def release_key(self, code):
        self.releases.pop(code, None)
        key = self.held.pop(code, None)
        if key:
            self.events.append('up ' + key)

    def release_all(self, _event=None):
        for deferred, _ in list(self.releases.values()):
            self.window.after_cancel(deferred)
        for code in list(self.held):
            self.release_key(code)

    def click(self, event):
        self.canvas.focus_force()
        x, y, width, height = self.geometry
        if x <= event.x < x + width and y <= event.y < y + height:
            self.events.append(f'click {(event.x-x)/width:.7f} {(event.y-y)/height:.7f}')

    def flush(self):
        if self.events:
            target = self.session / f'input-{self.batch:08}.txt'
            staged = self.session / 'input.partial'
            staged.write_text('\n'.join(self.events) + '\n', encoding='ascii')
            os.replace(staged, target)
            self.events.clear()
            self.batch += 1

    def close(self):
        if self.quit_time is None:
            self.release_all()
            self.events.append('quit')
            self.flush()
            self.quit_time = time.monotonic()
            self.window.withdraw()

    def pump(self):
        self.flush()
        if self.engine and self.engine.poll() is not None:
            self.window.destroy()
            return
        if self.quit_time is not None:
            if not self.engine or time.monotonic() - self.quit_time > 5:
                self.window.destroy()
                return
        else:
            path = self.session / 'frame.jpg'
            try:
                stamp = path.stat().st_mtime_ns
                size = (max(1,self.canvas.winfo_width()), max(1,self.canvas.winfo_height()))
                if stamp != self.stamp or size != self.size:
                    with Image.open(path) as fresh:
                        frame = fresh.convert('RGB')
                    frame.thumbnail(size, Image.Resampling.BILINEAR)
                    x = (size[0] - frame.width) // 2
                    y = (size[1] - frame.height) // 2
                    self.geometry = x, y, frame.width, frame.height
                    if self.photo and self.photo.width() == frame.width and self.photo.height() == frame.height:
                        self.photo.paste(frame)
                    else:
                        self.photo = ImageTk.PhotoImage(frame)
                        self.canvas.itemconfigure(self.picture, image=self.photo)
                    self.canvas.coords(self.picture, x, y)
                    self.canvas.itemconfigure(self.wait_text, state='hidden')
                    self.stamp, self.size = stamp, size
            except (FileNotFoundError, OSError):
                pass
        self.window.after(8, self.pump)

def run():
    args = argparse.ArgumentParser()
    args.add_argument('--attach', type=Path)
    args.add_argument('engine_args', nargs=argparse.REMAINDER)
    opts = args.parse_args()
    window = tk.Tk()
    scratch = ROOT / '.work' / 'display_fallback'
    scratch.mkdir(parents=True, exist_ok=True)
    context = None
    engine = None
    try:
        if opts.attach:
            session = opts.attach.resolve()
        else:
            context = tempfile.TemporaryDirectory(prefix='session-', dir=scratch)
            session = Path(context.name)
            options = [arg for arg in opts.engine_args if arg != '--']
            runner = Path(__file__).with_name('launch.sh')
            engine = subprocess.Popen([str(runner), '--engine', str(session), *options], start_new_session=True)
        View(window, session, engine)
        window.mainloop()
        return engine.returncode if engine and engine.returncode else 0
    finally:
        if engine and engine.poll() is None:
            os.killpg(engine.pid, signal.SIGTERM)
            try:
                engine.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(engine.pid, signal.SIGKILL)
                engine.wait()
        if context:
            context.cleanup()

if __name__ == '__main__':
    sys.exit(run())
