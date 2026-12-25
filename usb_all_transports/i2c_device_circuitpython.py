# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""HID over I2C device on CircuitPython, using ``i2ctarget``.

``i2ctarget`` has no interrupts: requests are answered from ``poll()``, and the bus is
held (clock stretching) until then. The specification allows 10 ms of that and the
assistive device standards 1 ms, so call ``poll()`` in place of ``time.sleep()``.
"""

import time

import i2ctarget

from .hid_over_i2c import Target
from .i2c import TargetDevice

# A host that reads less than was offered leaves bytes in the transmit FIFO, which then
# takes no more. After this long without progress the read is over. One byte takes
# 0.09 ms at 100 kHz.
_STALLED = 0.005


class CircuitPythonI2CDevice(TargetDevice):
    def __init__(self, port, hid_device):
        self._pin = None
        interrupt = None
        if port.interrupt is not None:
            import digitalio
            self._pin = digitalio.DigitalInOut(port.interrupt)
            self._pin.switch_to_output(True, digitalio.DriveMode.OPEN_DRAIN)
            interrupt = self._drive
        self.target = Target(hid_device, port.queue, interrupt)
        self._address = port.address
        self._i2c = i2ctarget.I2CTarget(port.scl, port.sda, (port.address,))

    def _drive(self, asserted):
        self._pin.value = not asserted

    def poll(self, seconds=0):
        end = time.monotonic() + seconds
        while True:
            request = self._i2c.request(timeout=-1)
            if request is not None:
                with request:
                    self._serve(request)
            elif time.monotonic() >= end:
                return

    def _serve(self, request):
        target = self.target
        if not request.is_read:
            for value in request.read():
                target.bus_write_byte(value)
            # A read after a repeated start arrives as the next request; ending the
            # write here leaves its register selected.
            target.bus_end()
            return
        target.bus_begin_read()
        reply = memoryview(target.reply)
        sent = 0
        moved = time.monotonic()
        while sent < len(reply):
            # write() takes only what fits in the FIFO (16 bytes on RP2350) and says so.
            count = request.write(reply[sent:])
            now = time.monotonic()
            if count:
                sent += count
                moved = now
            elif now - moved > _STALLED:
                break
        target.bus_sent(sent)
        target.bus_end()

    def deinit(self):
        self._i2c.deinit()
        if self._pin is not None:
            self._pin.deinit()
