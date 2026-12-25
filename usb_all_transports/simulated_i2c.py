# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""An I2C bus in memory, for tests and for trying the library with no hardware.

It has the methods of MicroPython's ``machine.I2C`` and runs the real protocol code on
both sides; only the wires are simulated::

    bus = SimulatedI2C()
    keyboard = enable(KEYBOARD, bus.device_port())
    host = Host(I2CHostPort(bus))
"""

from .hid_over_i2c import Target
from .i2c import TargetDevice, DEFAULT_ADDRESS
from .transport import DevicePort

_NO_ANSWER = 19     # ENODEV


class SimulatedI2C:
    def __init__(self):
        self.targets = {}
        self.log = None         # set to [] to record (address, "W" or "R", byte count)

    def device_port(self, address=DEFAULT_ADDRESS, interrupt=None, queue=8):
        return _SimulatedPort(self, address, interrupt, queue)

    def _target(self, address):
        if address not in self.targets:
            raise OSError(_NO_ANSWER)
        return self.targets[address]

    def writeto(self, address, data, stop=True):
        target = self._target(address)
        if self.log is not None:
            self.log.append((address, "W", len(data)))
        for value in data:
            target.bus_write_byte(value)
        if stop:
            target.bus_end()
        return len(data)

    def readfrom(self, address, count, stop=True):
        target = self._target(address)
        if self.log is not None:
            self.log.append((address, "R", count))
        data = bytes([target.bus_read_byte() for _ in range(count)])
        if stop:
            target.bus_end()
        return data


class _SimulatedPort(DevicePort):
    def __init__(self, bus, address, interrupt, queue):
        self._args = bus, address, interrupt, queue

    def attach(self, hid_device):
        bus, address, interrupt, queue = self._args
        device = _SimulatedDevice()
        device.target = Target(hid_device, queue, interrupt)
        device.deinit = lambda: bus.targets.pop(address, None)
        bus.targets[address] = device.target
        return device


class _SimulatedDevice(TargetDevice):
    pass


class SimulatedLine:
    """An interrupt line: give it to the device as ``interrupt`` and read ``value``."""

    value = True

    def __call__(self, asserted):
        self.value = not asserted
