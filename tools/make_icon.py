#!/usr/bin/env python3
"""Draws the app icon as a PNG.

Usage: make_icon.py OUTPUT.png [SIZE] [--square]

The launcher icon is 100 pixels with rounded corners (the default). The store
listing wants a larger one without rounded corners: 256 --square.
"""

import os
import sys

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

args = [a for a in sys.argv[1:] if a != "--square"]
SIZE = int(args[1]) if len(args) > 1 else 100
ROUNDED = "--square" not in sys.argv
# Shapes are drawn several times larger and scaled down, which smooths edges.
OVERSAMPLE = 4
BG = (15, 29, 42)
MINT = (102, 240, 198)
TEAL = (37, 177, 158)
LIGHT = (216, 255, 246)


def s(value):
    """Scale a measurement from the 100-pixel design."""
    return round(value * SIZE * OVERSAMPLE / 100)


def rect(color, x, y, w, h, radius=0):
    pygame.draw.rect(icon, color, (s(x), s(y), s(w), s(h)), border_radius=s(radius))


icon = pygame.Surface((SIZE * OVERSAMPLE, SIZE * OVERSAMPLE), pygame.SRCALPHA)
rect(BG, 0, 0, 100, 100, 22 if ROUNDED else 0)

# Draw the connecting cable behind the USB-C plug and Ethernet jack.
cable = [(31, 37), (31, 48), (32, 52), (35, 56), (39, 58),
         (63, 58), (67, 60), (69, 64), (69, 72)]
pygame.draw.lines(icon, TEAL, False, [(s(x), s(y)) for x, y in cable], s(7))
for x, y in cable:
    pygame.draw.circle(icon, TEAL, (s(x), s(y)), s(3.5))

# USB-C plug at the upper left.
rect(LIGHT, 20, 15, 22, 15, 5)
rect(BG, 24, 19, 14, 4, 2)
rect(MINT, 15, 26, 32, 15, 5)

# Ethernet jack at the lower right, with the stepped opening and contacts.
rect(MINT, 52, 65, 34, 21, 5)
rect(BG, 58, 69, 22, 10, 2)
rect(BG, 64, 77, 10, 5, 1)
for x in (62, 66, 70, 74):
    rect(LIGHT, x, 70, 2, 4, 1)

pygame.image.save(pygame.transform.smoothscale(icon, (SIZE, SIZE)), args[0])
