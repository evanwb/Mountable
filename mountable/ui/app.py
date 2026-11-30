"""The Mountable user interface for the 320x170 built-in screen."""

import argparse
import time
from pathlib import Path

from .. import service
from ..client import ServiceError, call
from . import display
from .display import HEIGHT, WIDTH, pygame

FONT_DIR = "/usr/share/fonts/truetype/dejavu/"

BG = (14, 16, 22)
PANEL = (30, 34, 46)
TEXT = (236, 239, 246)
DIM = (142, 150, 168)
ACCENT = (255, 176, 46)
GOOD = (84, 214, 124)
BAD = (244, 96, 96)

HEADER_H = 20
FOOTER_H = 15
BODY_TOP = HEADER_H + 2

def read_battery():
    """(percent, charging) from the battery gauge, or None without one."""
    try:
        for supply in sorted(Path("/sys/class/power_supply").iterdir()):
            if (supply / "type").read_text().strip() == "Battery":
                percent = int((supply / "capacity").read_text())
                status = (supply / "status").read_text().strip()
                return max(0, min(100, percent)), status in ("Charging", "Full")
    except (OSError, ValueError):
        pass
    return None


class UI:
    """Drawing helpers shared by all screens."""

    def __init__(self):
        pygame.font.init()
        self.surface = display.new_surface()
        self.font = pygame.font.Font(FONT_DIR + "DejaVuSans.ttf", 12)
        self.bold = pygame.font.Font(FONT_DIR + "DejaVuSans-Bold.ttf", 12)
        self.small = pygame.font.Font(FONT_DIR + "DejaVuSans.ttf", 10)
        self.big = pygame.font.Font(FONT_DIR + "DejaVuSans-Bold.ttf", 15)
        self.battery = None   # (percent, charging), set by the app

    def fit(self, text, font, width):
        if font.size(text)[0] <= width:
            return text
        while text and font.size(text + "…")[0] > width:
            text = text[:-1]
        return text.rstrip() + "…"

    def text(self, text, pos, font=None, color=TEXT, width=None, align="left"):
        font = font or self.font
        if width is not None:
            text = self.fit(text, font, width)
        image = font.render(text, True, color)
        x, y = pos
        if align == "right":
            x -= image.get_width()
        elif align == "center":
            x -= image.get_width() // 2
        self.surface.blit(image, (x, y))
        return image.get_width()

    def wrap(self, text, font, width, max_lines):
        lines, line = [], ""
        for word in text.split():
            trial = f"{line} {word}".strip()
            if font.size(trial)[0] <= width:
                line = trial
                continue
            lines.append(line)
            line = word
        lines.append(line)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = self.fit(lines[-1] + " …", font, width)
        return [l for l in lines if l]

    def paragraph(self, text, pos, width, font=None, color=TEXT, max_lines=3, align="left"):
        font = font or self.font
        x, y = pos
        for line in self.wrap(text, font, width, max_lines):
            self.text(line, (x, y), font, color, align=align)
            y += font.get_linesize()
        return y

    def battery_gauge(self):
        """Draw the battery at the right of the header; return the width used."""
        if not self.battery:
            return 0
        percent, charging = self.battery
        color = GOOD if charging else BAD if percent <= 15 else TEXT
        s = self.surface
        x = WIDTH - 6 - 18
        pygame.draw.rect(s, color, (x, 6, 16, 9), 1, border_radius=2)
        pygame.draw.rect(s, color, (x + 16, 9, 2, 3))
        filled = round(12 * percent / 100)
        if filled:
            pygame.draw.rect(s, color, (x + 2, 8, filled, 5))
        label = self.text(f"{percent}%", (x - 4, 3), self.small, color, align="right")
        return 18 + 4 + label + 8

    def frame(self, title, hints):
        self.surface.fill(BG)
        pygame.draw.rect(self.surface, PANEL, (0, 0, WIDTH, HEADER_H))
        used = self.battery_gauge()
        self.text(title, (6, 2), self.bold, ACCENT, width=WIDTH - 20 - used)
        pygame.draw.rect(self.surface, PANEL, (0, HEIGHT - FOOTER_H, WIDTH, FOOTER_H))
        self.text(hints, (6, HEIGHT - FOOTER_H + 1), self.small, DIM, width=WIDTH - 12)


class Screen:
    title = "Mountable"
    hints = ""
    animated = False

    def __init__(self, app):
        self.app = app

    def draw(self, ui):
        ui.frame(self.title, self.hints)
        self.body(ui)


class Unlock(Screen):
    """Asks for the device password and starts the service with it."""

    title = "Device password"
    hints = "Enter start   Esc exit"
    text_input = True   # keys arrive as typed characters
    animated = True     # the last character shows briefly, then hides
    SHOW_LAST = 1.0     # seconds

    def __init__(self, app):
        super().__init__(app)
        self.password = ""
        self.typed_at = 0.0
        self.message, self.color = "", DIM

    def key(self, key):
        if key == "esc":
            self.app.running = False
        elif key == "enter":
            self.submit()
        elif key == "backspace":
            self.password = self.password[:-1]
        elif len(key) == 1 and len(self.password) < 128:
            self.password += key
            self.typed_at = time.monotonic()
            self.message = ""

    def submit(self):
        if not self.password:
            return
        self.message, self.color = "Starting…", DIM
        self.app.draw()
        error = service.start(self.password)
        self.password = ""
        self.message, self.color = error, BAD
        if not error:
            self.app.poll()

    def body(self, ui):
        y = ui.paragraph("Mountable needs the device password to control the USB port. "
                         "It is used once to start the service and is not saved.",
                         (10, BODY_TOP + 6), WIDTH - 20, max_lines=3)
        rect = pygame.Rect(10, y + 8, WIDTH - 20, 24)
        pygame.draw.rect(ui.surface, PANEL, rect, border_radius=5)
        pygame.draw.rect(ui.surface, ACCENT, rect, 1, border_radius=5)
        if self.password:
            # Show the character just typed for a moment, as phones do: on
            # this keyboard it is the only way to see what a key produced.
            shown = "●" * min(len(self.password), 26)
            if time.monotonic() - self.typed_at < self.SHOW_LAST:
                shown = shown[:-1] + self.password[-1]
            ui.text(shown, (rect.x + 8, rect.y + 5), ui.font, TEXT)
        else:
            ui.text("Type the password, then press Enter", (rect.x + 8, rect.y + 5), ui.font, DIM)
        if self.message:
            ui.text(self.message, (WIDTH // 2, rect.bottom + 6), ui.font, self.color,
                    width=WIDTH - 20, align="center")


class UsbNet(Screen):
    title = "USB network"
    hints = "S start   X stop   Esc exit"

    def key(self, key):
        if key == "s":
            self.app.request("net_up")
        elif key in ("x", "down"):   # The built-in keyboard maps X to Down.
            self.app.request("net_down")
        elif key == "esc":
            self.app.running = False

    def body(self, ui):
        net = self.app.status.get("net", {})
        up = net.get("up")
        ui.text("Up" if up else "Down", (WIDTH // 2, BODY_TOP + 4), ui.big,
                GOOD if up else DIM, align="center")
        switch = {"host": "Host", "device": "Slave"}.get(net.get("switch"), "Unknown")
        rows = (
            ("Interface", net.get("iface")),
            ("Function", net.get("function")),
            ("Switch", switch),
            ("Device IP", net.get("device_ip")),
            ("Host IP", net.get("host_ip")),
        )
        for i, (label, value) in enumerate(rows):
            y = BODY_TOP + 30 + i * 16
            ui.text(label, (16, y), ui.small, DIM)
            ui.text(value or "—", (128, y), ui.small)
        if not up:
            note = "Set switch to Slave and connect USB-C2."
        elif net.get("state") in ("configured", "suspended"):
            note = "USB host connected."
        else:
            note = "Waiting for a host on USB-C2."
        ui.text(note, (WIDTH // 2, BODY_TOP + 113), ui.small, ACCENT, align="center")


class App:
    POLL_INTERVAL = 1.0

    def __init__(self, screen, keyboard):
        self.ui = UI()
        self.screen = screen
        self.keyboard = keyboard
        self.status = {}
        self.running = True
        self.service_down = False
        self._toast = ("", 0, TEXT)
        self._battery_read = float("-inf")
        self.network = UsbNet(self)
        self.unlock = Unlock(self)
        self.poll()
        if self.service_down and not service.start():   # works where sudo asks no password
            self.poll()

    @property
    def current_screen(self):
        return self.unlock if self.service_down else self.network

    def toast(self, message, error=False):
        self._toast = (message, time.monotonic() + (4 if error else 2), BAD if error else GOOD)

    def request(self, cmd, timeout=30, **params):
        """Call the service; on failure show the error and return None."""
        try:
            reply = call(cmd, timeout=timeout, **params)
        except ServiceError as e:
            self.toast(str(e), error=True)
            return None
        self.poll()
        return reply

    def poll(self):
        if time.monotonic() - self._battery_read >= 15:
            self._battery_read = time.monotonic()
            self.ui.battery = read_battery()
        try:
            self.status = call("status", timeout=5)
            self.unlock.password = ""
            self.service_down = False
        except ServiceError:
            self.service_down = True

    def draw(self):
        ui = self.ui
        self.current_screen.draw(ui)
        message, until, color = self._toast
        if message and time.monotonic() < until:
            width = min(WIDTH - 20, ui.font.size(message)[0] + 20)
            rect = pygame.Rect((WIDTH - width) // 2, HEIGHT - FOOTER_H - 26, width, 22)
            pygame.draw.rect(ui.surface, PANEL, rect, border_radius=6)
            pygame.draw.rect(ui.surface, color, rect, 1, border_radius=6)
            ui.text(message, (rect.centerx, rect.y + 4), ui.font, color, width=width - 12, align="center")
        self.screen.show(ui.surface)

    def run(self):
        last_poll = 0.0
        while self.running:
            self.draw()
            top = self.current_screen
            busy = top.animated or time.monotonic() < self._toast[1]
            self.keyboard.text = getattr(top, "text_input", False)
            for key in self.keyboard.read(0.2 if busy else self.POLL_INTERVAL):
                self.current_screen.key(key)
            if getattr(self.keyboard, "finished", False):
                break
            if time.monotonic() - last_poll >= self.POLL_INTERVAL:
                last_poll = time.monotonic()
                self.poll()
        self.draw()


def main():
    parser = argparse.ArgumentParser(prog="mountable", description="Mountable user interface")
    parser.add_argument("--keys", help="comma-separated keys to replay, then exit (for testing)")
    parser.add_argument("--image", help="write the last frame to this file instead of the screen")
    args = parser.parse_args()

    from . import keys
    screen = display.ImageFile(args.image) if args.image else display.Framebuffer()
    keyboard = keys.ScriptedKeys(args.keys.split(",")) if args.keys is not None else keys.Keyboard()
    App(screen, keyboard).run()


if __name__ == "__main__":
    main()
