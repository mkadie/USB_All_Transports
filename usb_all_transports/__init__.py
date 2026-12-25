# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""USB HID reports over transports other than USB, on Python, MicroPython and CircuitPython.

Device side, after CircuitPython's ``usb_hid``::

    import usb_all_transports as uat
    port = uat.I2CDevicePort(scl=board.SCL, sda=board.SDA)   # the connection point
    keyboard = uat.enable(uat.KEYBOARD, port)
    keyboard.send_report(uat.keyboard_report(uat.SELECT))

Host side, after CircuitPython's ``usb_host.Port``::

    port = uat.I2CHostPort(board.I2C())
    for device in uat.Host(port).scan():
        print(device, device.read())

I2C is the first transport (HID over I2C 1.0). docs/ADDING_A_TRANSPORT.md says how to
add another.
"""

from .hid import (
    HIDDevice, KEYBOARD, MOUSE, INPUT, OUTPUT, FEATURE, parse_report_descriptor,
)
from .actions import (
    UP, DOWN, LEFT, RIGHT, SELECT, BACK, HOME, AUX, ACTION_NAMES,
    keyboard_report, ActionReader,
)
from .transport import TransportError, DeviceLost, enable
from .host import Host
from .i2c import I2CHostPort, I2CDevicePort

__version__ = "0.1.0"
