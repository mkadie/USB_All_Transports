# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""HID over I2C device on MicroPython, using ``machine.I2CTarget``.

The bus is served from a hard interrupt, so the application need not call ``poll()``
and the clock is stretched only for as long as the handler takes to run.
"""

import time

import machine

from .hid_over_i2c import Target
from .i2c import TargetDevice


class MicroPythonI2CDevice(TargetDevice):
    def __init__(self, port, hid_device, I2CTarget):
        self._pin = None
        interrupt = None
        if port.interrupt is not None:
            self._pin = port.interrupt
            self._pin.init(machine.Pin.OPEN_DRAIN, value=1)
            interrupt = self._drive
        self._saved = 0
        self.target = Target(hid_device, port.queue, interrupt, self._lock, self._unlock)
        self._byte = bytearray(1)
        self._READ = I2CTarget.IRQ_READ_REQ
        self._WRITE = I2CTarget.IRQ_WRITE_REQ
        self._END = I2CTarget.IRQ_END_READ | I2CTarget.IRQ_END_WRITE
        self._i2c = I2CTarget(port.i2c_id, port.address, scl=port.scl, sda=port.sda)
        self._irq = self._i2c.irq(
            self._handle, trigger=self._READ | self._WRITE | self._END, hard=True)

    def _lock(self):
        self._saved = machine.disable_irq()

    def _unlock(self):
        machine.enable_irq(self._saved)

    def _drive(self, asserted):
        self._pin.value(0 if asserted else 1)

    def _handle(self, i2c):
        flags = self._irq.flags()
        # Several events can be reported together: take them in the order of the bus.
        if flags & self._WRITE:
            while i2c.readinto(self._byte):
                self.target.bus_write_byte(self._byte[0])
        if flags & self._READ:
            self._byte[0] = self.target.bus_read_byte()
            i2c.write(self._byte)
        if flags & self._END:
            self.target.bus_end()

    def poll(self, seconds=0):
        time.sleep(seconds)

    def deinit(self):
        self._i2c.deinit()
