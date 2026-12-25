# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""HID over I2C: the connection points, and the host side of the protocol."""

import time


from .hid_over_i2c import (
    Target, command, get16, put16, OP_RESET, OP_GET_REPORT, OP_SET_REPORT, OP_SET_POWER,
    REG_HID_DESCRIPTOR, HID_DESCRIPTOR_LENGTH, BCD_VERSION,
)
from .transport import (
    HostPort, HostTransport, DevicePort, DeviceTransport, TransportError,
)

# The block for assistive devices, from I2C-ADDRESSES.md in
# https://github.com/mkadie/Standards-For-Assistive-Devices. A host probes nothing else
# unless told to: writing to an unknown chip can change its settings.
DEFAULT_ADDRESS = 0x64
ADDRESS_BLOCK = (0x64, 0x65, 0x66, 0x67)

_RESET_TIMEOUT = 1.0        # seconds; what Linux allows (the specification allows 5)


# --- Host -------------------------------------------------------------------------

class I2CHostPort(HostPort):
    """Where the host meets the I2C bus.

    ``bus``: a CircuitPython or Blinka ``busio.I2C``, a MicroPython ``machine.I2C``, or
    a Linux bus number such as 1 for ``/dev/i2c-1``.
    ``interrupt``: optional input pin object on the device's interrupt line (active low).
    Only for a single device; without it the host polls.
    """

    def __init__(self, bus, interrupt=None, addresses=ADDRESS_BLOCK,
                 descriptor_register=REG_HID_DESCRIPTOR):
        if isinstance(bus, (int, str)):
            from .linux_i2c import LinuxI2C
            bus = LinuxI2C(bus)
        elif hasattr(bus, "try_lock"):
            bus = _BusioBus(bus)
        elif not hasattr(bus, "write_then_read"):
            bus = _MachineBus(bus)
        self.bus = bus
        self.interrupt = interrupt
        self.addresses = tuple(addresses)
        self.descriptor_register = descriptor_register
        if interrupt is not None and len(self.addresses) != 1:
            raise ValueError("an interrupt line needs addresses=(one address,)")

    def scan(self):
        found = []
        for address in self.addresses:
            transport = HIDOverI2C(self, address)
            try:
                transport.read_descriptor()
            except (OSError, TransportError):
                continue        # nothing there, or not HID over I2C
            found.append(transport)
        return found


class _BusioBus:
    def __init__(self, i2c):
        self._i2c = i2c

    def _run(self, method, *args):
        while not self._i2c.try_lock():
            time.sleep(0)
        try:
            method(*args)
        finally:
            self._i2c.unlock()

    def write(self, address, data):
        self._run(self._i2c.writeto, address, data)

    def read(self, address, count):
        buf = bytearray(count)
        self._run(self._i2c.readfrom_into, address, buf)
        return buf

    def write_then_read(self, address, data, count):
        buf = bytearray(count)
        self._run(self._i2c.writeto_then_readfrom, address, data, buf)
        return buf


class _MachineBus:
    def __init__(self, i2c):
        self._i2c = i2c

    def write(self, address, data):
        self._i2c.writeto(address, data)

    def read(self, address, count):
        return self._i2c.readfrom(address, count)

    def write_then_read(self, address, data, count):
        self._i2c.writeto(address, data, False)     # no stop: repeated start follows
        return self._i2c.readfrom(address, count)


class HIDOverI2C(HostTransport):
    def __init__(self, port, address):
        self._bus = port.bus
        self._interrupt = port.interrupt
        self._descriptor_register = port.descriptor_register
        self._address = address
        self.location = "I2C 0x{:02x}".format(address)
        self._d = None
        self.reset_confirmed = False
        self.bad_reads = 0

    def read_descriptor(self):
        d = self._bus.write_then_read(
            self._address, _le16(self._descriptor_register), HID_DESCRIPTOR_LENGTH)
        if get16(d, 0) != HID_DESCRIPTOR_LENGTH or get16(d, 2) != BCD_VERSION:
            raise TransportError("no HID over I2C 1.0 descriptor")
        (self._report_length, self._report_register, _, self._max_input,
         self._output_register, self._max_output, self._command_register,
         self._data_register, self.vendor_id, self.product_id, self.version
         ) = [get16(d, i) for i in range(4, 26, 2)]
        if self._max_input < 2 or not self._report_length:
            raise TransportError("HID descriptor has impossible lengths")
        self._d = d

    def open(self):
        if self._d is None:
            self.read_descriptor()
        self.set_power(True)
        time.sleep(0.06)        # as Windows and Linux do: some devices need it
        self._reset()
        self.report_descriptor = bytes(self._bus.write_then_read(
            self._address, _le16(self._report_register), self._report_length))

    def _reset(self):
        self.reset_confirmed = False
        self._command(command(OP_RESET))
        waited = 0.0
        while waited < _RESET_TIMEOUT:
            if self._ready():
                try:
                    if get16(self._bus.read(self._address, self._max_input), 0) == 0:
                        self.reset_confirmed = True
                        return
                except OSError:
                    pass        # a device may not answer while it restarts
            time.sleep(0.005)
            waited += 0.005
        # Like Linux, carry on: some devices never confirm.

    def _ready(self):
        pin = self._interrupt
        if pin is None:
            return True
        return not (pin.value() if callable(pin.value) else pin.value)

    def _command(self, *parts):
        self._bus.write(self._address, _le16(self._command_register) + b"".join(parts))

    def read_input(self):
        if not self._ready():
            return None
        data = self._bus.read(self._address, self._max_input)
        length = get16(data, 0)
        if length == 0:         # nothing to say, or the device has just reset itself
            return None
        if not 2 < length <= self._max_input:
            self.bad_reads += 1
            return None
        return data[2:length]

    def get_report(self, report_type, report_id, length, numbered):
        head = 3 if numbered else 2
        data = self._bus.write_then_read(
            self._address,
            _le16(self._command_register) + command(OP_GET_REPORT, report_type, report_id)
            + _le16(self._data_register), head + length)
        got = get16(data, 0)
        if got <= 2:
            return None
        if got != head + length or (numbered and data[2] != report_id):
            raise TransportError("wrong reply to GET_REPORT")
        return bytes(data[head:])

    def _packed(self, report_id, payload, numbered):
        body = (bytes((report_id,)) if numbered else b"") + bytes(payload)
        return _le16(2 + len(body)) + body

    def set_report(self, report_type, report_id, payload, numbered):
        self._command(command(OP_SET_REPORT, report_type, report_id),
                      _le16(self._data_register),
                      self._packed(report_id, payload, numbered))

    def write_output(self, report_id, payload, numbered):
        if not self._output_register:
            raise TransportError("the device takes no output reports")
        self._bus.write(self._address, _le16(self._output_register)
                        + self._packed(report_id, payload, numbered))

    def set_power(self, on):
        self._command(command(OP_SET_POWER, 0, 0 if on else 1))


def _le16(value):
    buf = bytearray(2)
    put16(buf, 0, value)
    return bytes(buf)


# --- Device -----------------------------------------------------------------------

class I2CDevicePort(DevicePort):
    """Where the device meets the I2C bus.

    ``scl``, ``sda``: pins, as CircuitPython's ``board.SCL`` or MicroPython's ``Pin(5)``.
    ``interrupt``: optional pin for the interrupt line, driven low while a report waits.
    ``i2c_id``: MicroPython only, the I2C peripheral number that owns the pins.
    """

    def __init__(self, scl, sda, address=DEFAULT_ADDRESS, interrupt=None, i2c_id=0,
                 queue=8):
        self.scl = scl
        self.sda = sda
        self.address = address
        self.interrupt = interrupt
        self.i2c_id = i2c_id
        self.queue = queue

    def attach(self, hid_device):
        try:
            import i2ctarget
        except ImportError:
            i2ctarget = None
        if i2ctarget is not None:
            from .i2c_device_circuitpython import CircuitPythonI2CDevice
            return CircuitPythonI2CDevice(self, hid_device)
        try:
            from machine import I2CTarget
        except ImportError:
            raise NotImplementedError(
                "this Python cannot be an I2C device: it has neither i2ctarget "
                "(CircuitPython) nor machine.I2CTarget (MicroPython 1.26 or later)")
        from .i2c_device_micropython import MicroPythonI2CDevice
        return MicroPythonI2CDevice(self, hid_device, I2CTarget)


class TargetDevice(DeviceTransport):
    """What every I2C device port shares: the calls that go straight to the Target."""

    target = None

    def send_report(self, report, report_id=None):
        return self.target.send_report(report, report_id)

    def get_last_received_report(self, report_id=None):
        return self.target.get_last_received_report(report_id)

    def get_feature(self, report_id=None, only_new=False):
        return self.target.get_feature(report_id, only_new)

    def set_feature(self, value, report_id=None):
        self.target.set_feature(value, report_id)

    @property
    def resets(self):
        return self.target.resets
