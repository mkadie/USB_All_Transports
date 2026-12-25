# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The eight standard actions, as keys of a HID keyboard.

Bit numbers and usages are those of MAPPING.md section 2 in
https://github.com/mkadie/Standards-For-Assistive-Devices
"""

UP = 0x01
DOWN = 0x02
LEFT = 0x04
RIGHT = 0x08
SELECT = 0x10
BACK = 0x20
HOME = 0x40
AUX = 0x80

ACTION_NAMES = ("UP", "DOWN", "LEFT", "RIGHT", "SELECT", "BACK", "HOME", "AUX")
ACTION_KEYS = (0x52, 0x51, 0x50, 0x4F, 0x28, 0x29, 0x4A, 0x2B)


def keyboard_report(actions=0, modifiers=0):
    """The 8-byte keyboard report that holds the given actions (at most six)."""
    keys = [ACTION_KEYS[i] for i in range(8) if actions & (1 << i)]
    if len(keys) > 6:
        raise ValueError("a keyboard report holds six keys")
    return bytes([modifiers, 0] + keys + [0] * (6 - len(keys)))


class ActionReader:
    """Turns keyboard reports back into actions, for a host.

    After ``update()``: ``held`` is what is down now, ``pressed`` and ``released`` are
    what changed. ``update(None)`` releases everything; call it when a device is lost.
    """

    def __init__(self):
        self.held = self.pressed = self.released = 0

    def update(self, report):
        now = 0
        if report is not None:
            for i in range(8):
                if ACTION_KEYS[i] in report[2:8]:
                    now |= 1 << i
        self.pressed = now & ~self.held
        self.released = self.held & ~now
        self.held = now
        return self.pressed

    @staticmethod
    def names(mask):
        return [ACTION_NAMES[i] for i in range(8) if mask & (1 << i)]
