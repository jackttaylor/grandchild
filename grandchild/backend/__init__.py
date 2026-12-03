"""Backends gather facts about the computer and carry out fixes.

* ``WindowsBackend`` talks to the real computer.
* ``DemoBackend`` returns realistic made-up data. It is used on non-Windows computers,
  by the test suite, and with ``--demo`` so anyone can try the interface safely.
"""

from __future__ import annotations

import sys


def get_backend(demo: bool = False):
    if demo or sys.platform != "win32":
        from grandchild.backend.demo import DemoBackend

        return DemoBackend()
    from grandchild.backend.windows import WindowsBackend

    return WindowsBackend()
