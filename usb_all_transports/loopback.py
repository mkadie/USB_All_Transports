# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The smallest possible transport: host and device in one program, reports by hand-over.

It is here as the worked example for docs/ADDING_A_TRANSPORT.md and as proof that
nothing above transport.py depends on I2C. The tests run the same checks on both.
"""

from .hid import INPUT, OUTPUT, FEATURE
from .transport import HostPort, HostTransport, DevicePort, DeviceTransport


class Loopback(HostPort, DevicePort):
    """Both connection points of one link."""

    def __init__(self):
        self.device = None

    def attach(self, hid_device):
        self.device = _LoopbackDevice(self, hid_device)
        return self.device

    def scan(self):
        return [_LoopbackHost(self)] if self.device else []


class _LoopbackDevice(DeviceTransport):
    def __init__(self, link, hid):
        self._link = link
        self.hid = hid
        self.queue = []
        self.values = {}        # (type, id): newest payload
        self.fresh = set()
        self.resets = 0

    def send_report(self, report, report_id=None):
        rid = self.hid.resolve_id(report_id)
        if len(report) != self.hid.in_report_lengths[self.hid.report_ids.index(rid)]:
            raise ValueError("wrong length for input report {}".format(rid))
        self.values[(INPUT, rid)] = bytes(report)
        self.queue.append((bytes((rid,)) if self.hid.numbered else b"") + bytes(report))
        return True

    def get_last_received_report(self, report_id=None):
        key = (OUTPUT, self.hid.resolve_id(report_id))
        if key not in self.fresh:
            return None
        self.fresh.remove(key)
        return self.values[key]

    def set_feature(self, value, report_id=None):
        self.values[(FEATURE, self.hid.resolve_id(report_id))] = bytes(value)

    def get_feature(self, report_id=None, only_new=False):
        key = (FEATURE, self.hid.resolve_id(report_id))
        if only_new and key not in self.fresh:
            return None
        self.fresh.discard(key)
        return self.values[key]

    def deinit(self):
        self._link.device = None


class _LoopbackHost(HostTransport):
    location = "loopback"

    def __init__(self, link):
        self._link = link

    def _device(self):
        if self._link.device is None:
            raise OSError(19)
        return self._link.device

    def open(self):
        device = self._device()
        device.queue = []
        device.resets += 1
        self.vendor_id = device.hid.vendor_id
        self.product_id = device.hid.product_id
        self.version = device.hid.version
        self.report_descriptor = device.hid.report_descriptor

    def read_input(self):
        queue = self._device().queue
        return queue.pop(0) if queue else None

    def get_report(self, report_type, report_id, length, numbered):
        return self._device().values.get((report_type, report_id))

    def set_report(self, report_type, report_id, payload, numbered):
        device = self._device()
        device.values[(report_type, report_id)] = bytes(payload)
        device.fresh.add((report_type, report_id))

    def write_output(self, report_id, payload, numbered):
        self.set_report(OUTPUT, report_id, payload, numbered)
