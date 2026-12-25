"""Sign-in screen for services that confirm the account on another device: a QR code and a short code."""

import os
import threading
import time

import xbmcgui

from resources.lib.core import kodi, qr

POLL_SECONDS = 5
# A code lasts about five minutes; a new one replaces it while the user is still there
CODE_ATTEMPTS = 3
CONFIRMED, CANCELLED, TIMED_OUT = 'confirmed', 'cancelled', 'timed_out'

CENTER = 0x00000002
CLOSE_ACTIONS = (9, 10, 92, 216)  # BACK / ESC / NAV_BACK
WHITE = '0xFFFFFFFF'
SOFT = '0xFFCBD5E1'


class _Dialog(xbmcgui.WindowDialog):
    """Coordinates are in Kodi's 1280x720 virtual grid."""

    def __init__(self, title, address, qr_path, background):
        super().__init__()

        def label(x, y, width, height, text, font, color=WHITE, alignment=0):
            control = xbmcgui.ControlLabel(x, y, width, height, text, font=font, textColor=color, alignment=alignment)
            self.addControl(control)
            return control

        self.addControl(xbmcgui.ControlImage(0, 0, 1280, 720, background))
        label(0, 60, 1280, 50, f'[B]{title}[/B]', 'font14', alignment=CENTER)
        self.addControl(xbmcgui.ControlImage(110, 165, 380, 380, qr_path))
        label(560, 170, 660, 40, kodi.lang(35306), 'font13')
        label(560, 212, 660, 40, kodi.lang(35307, f'[B]{address}[/B]'), 'font12', SOFT)
        label(560, 282, 660, 40, kodi.lang(35308), 'font13')
        self.code = label(560, 335, 660, 70, '', 'font45')
        self.status = label(560, 440, 660, 40, '', 'font12', SOFT)
        self.cancel = xbmcgui.ControlButton(
            540, 600, 200, 50, kodi.lang(35310), alignment=CENTER | 0x00000004, textColor=WHITE, focusedColor='0xFFE11D48'
        )
        self.addControl(self.cancel)
        self.setFocus(self.cancel)

    def onControl(self, control):
        if control == self.cancel:
            self.close()

    def onAction(self, action):
        if action.getId() in CLOSE_ACTIONS:
            self.close()


def _show_code(code):
    half = len(code) // 2
    return f'[B]{code[:half]} {code[half:]}[/B]'


def run(title, address, request_code, poll, qr_url=''):
    """Show codes until the user confirms one on another device; return how it ended.

    request_code() returns (code to show, seconds it lasts, key for poll) and raises when it fails.
    poll(key) returns True once confirmed, None when the code is no longer valid and False otherwise.
    qr_url is what the QR code opens, when it is not the address on the screen.
    """
    # Asked before the screen opens, so a failure here never leaves an empty screen behind
    first = request_code()
    kodi.ensure_data_dir()
    qr_path = os.path.join(kodi.DATA_PATH, f"qr_{''.join(ch for ch in address if ch.isalnum())}.png")
    qr.save_qr_png(qr_url or f'https://{address}', qr_path)
    background = os.path.join(kodi.DATA_PATH, 'login_background.png')
    qr.save_solid_png(background, (17, 19, 24))

    dialog = _Dialog(title, address, qr_path, background)
    stop = threading.Event()
    result = [CANCELLED]

    def wait_for(code, lifetime, key):
        dialog.code.setLabel(_show_code(code))
        started = time.monotonic()
        next_poll = started + POLL_SECONDS
        while True:
            now = time.monotonic()
            left = int(started + lifetime - now)
            if left <= 0:
                return None
            dialog.status.setLabel(kodi.lang(35309, f'{left // 60}:{left % 60:02d}'))
            if now >= next_poll:
                confirmed = poll(key)
                if confirmed or confirmed is None:
                    return confirmed
                next_poll = time.monotonic() + POLL_SECONDS
            if stop.wait(0.5):
                return False

    def work():
        try:
            current = first
            for attempt in range(CODE_ATTEMPTS):
                if attempt:
                    current = request_code()
                confirmed = wait_for(*current)
                if confirmed:
                    result[0] = CONFIRMED
                if confirmed is not None:
                    return
            result[0] = TIMED_OUT
        except Exception as exc:
            kodi.log_error(f'Code sign-in interrupted: {type(exc).__name__}: {exc}')
            result[0] = TIMED_OUT
        finally:
            if not stop.is_set():
                dialog.close()

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    try:
        dialog.doModal()
    finally:
        stop.set()
        worker.join(20)
    return result[0]
