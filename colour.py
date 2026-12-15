# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

"""
Colours for terminal messages, one rule per colour: green for done, yellow for
important hints, red for not accepted.

A colour code is a short sequence of characters that the terminal does not
print but obeys: ESC [ 32 m switches to green, ESC [ 0 m back to normal. The
codes used here are the terminal's standard colours, so each terminal theme
picks a shade that reads well on its own background.
"""

import os
import sys

GREEN = "32"
YELLOW = "33"
RED = "31"
ESC = "\033"  # the escape character that starts every colour code

# Set by init() at startup; False until then, so tests and imports print plain text.
enabled = False


def colour_wanted(stream=None, environ=None):
    """
    Return True if colour codes should be written to the stream (standard
    output by default): only when it is a terminal, and not when the NO_COLOR
    environment variable is set to a non-empty value (the convention described
    at no-color.org). A file or a pipe would otherwise receive the codes as
    unreadable characters.
    """
    stream = sys.stdout if stream is None else stream
    environ = os.environ if environ is None else environ
    if environ.get("NO_COLOR"):
        return False
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty())


def _enable_windows_colour():
    """
    Ask the Windows console to obey colour codes, and return True if it
    agreed. The older Windows console prints them as text unless this mode is
    switched on; Windows Terminal obeys them anyway.
    """
    import ctypes  # Windows only: the windll attribute exists only there

    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-11)  # -11: standard output
    mode = ctypes.c_uint32()
    if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        return False
    enable_virtual_terminal_processing = 0x0004
    return bool(
        kernel32.SetConsoleMode(handle, mode.value | enable_virtual_terminal_processing)
    )


def init():
    """
    Decide once, at startup, whether messages are coloured.
    """
    global enabled
    enabled = colour_wanted()
    if enabled and os.name == "nt":
        enabled = _enable_windows_colour()


def _paint(code, text):
    """
    Return the text wrapped in the colour code and the code back to normal,
    or the text unchanged if colour is off.
    """
    if not enabled:
        return text
    return f"{ESC}[{code}m{text}{ESC}[0m"


def green(text):
    """Done: a selection confirmed or an action completed."""
    return _paint(GREEN, text)


def yellow(text):
    """Important hint: prevents a mistake SwimSQL cannot detect afterwards."""
    return _paint(YELLOW, text)


def red(text):
    """Not accepted: a refusal or an input error."""
    return _paint(RED, text)
