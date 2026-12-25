# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The host side above any transport: find devices and read their reports."""

from .hid import parse_report_descriptor, INPUT, OUTPUT, FEATURE
from .transport import TransportError, DeviceLost

_LOST_AFTER = 3     # consecutive failed transfers


class RemoteDevice:
    """A HID device found by ``Host.scan()``."""

    def __init__(self, transport):
        self.transport = transport
        self.location = transport.location
        self.vendor_id = transport.vendor_id
        self.product_id = transport.product_id
        self.version = transport.version
        self.report_descriptor = transport.report_descriptor
        self._lengths, self.usages = parse_report_descriptor(self.report_descriptor)
        self.numbered = any(rid for _, rid in self._lengths)
        self._failures = 0

    def __repr__(self):
        return "<RemoteDevice {:04x}:{:04x} at {} usages {}>".format(
            self.vendor_id, self.product_id, self.location,
            ["{:02x}:{:02x}".format(p, u) for p, u in self.usages])

    def _length(self, report_type, report_id):
        try:
            return self._lengths[(report_type, report_id)]
        except KeyError:
            raise ValueError("the device has no such report")

    def read(self):
        """Next ``(report_id, payload)``, or None. Raises DeviceLost when it is gone."""
        try:
            report = self.transport.read_input()
        except OSError:
            self._failures += 1
            if self._failures >= _LOST_AFTER:
                raise DeviceLost("no answer at {}".format(self.location))
            return None
        self._failures = 0
        if report is None:
            return None
        report_id = report[0] if self.numbered else 0
        payload = report[1:] if self.numbered else report
        if len(payload) != self._lengths.get((INPUT, report_id)):
            raise TransportError("input report {} has a wrong length".format(report_id))
        return report_id, bytes(payload)

    def get_input(self, report_id=0):
        """The device's current input report, whether or not it changed."""
        return self.transport.get_report(
            INPUT, report_id, self._length(INPUT, report_id), self.numbered)

    def get_feature(self, report_id=0):
        return self.transport.get_report(
            FEATURE, report_id, self._length(FEATURE, report_id), self.numbered)

    def set_feature(self, payload, report_id=0):
        self._check(FEATURE, report_id, payload)
        self.transport.set_report(FEATURE, report_id, payload, self.numbered)

    def write(self, payload, report_id=0):
        """Send an output report, for example keyboard LEDs."""
        self._check(OUTPUT, report_id, payload)
        self.transport.write_output(report_id, payload, self.numbered)

    def _check(self, report_type, report_id, payload):
        length = self._length(report_type, report_id)
        if len(payload) != length:
            raise ValueError("report must be {} bytes".format(length))

    def set_power(self, on):
        self.transport.set_power(on)

    def close(self):
        self.transport.close()


class Host:
    """Finds devices on a host port."""

    def __init__(self, port):
        self.port = port
        self.errors = []

    def scan(self):
        """Open every device present. Ones that fail to open are listed in ``errors``."""
        found = []
        self.errors = []
        for transport in self.port.scan():
            try:
                transport.open()
                found.append(RemoteDevice(transport))
            except (OSError, ValueError, TransportError) as e:
                self.errors.append((transport.location, e))
        return found
