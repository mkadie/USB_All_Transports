# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""What a transport must provide. Everything above this file is transport-neutral.

A transport supplies up to four small classes:

* a host port and a device port: the *connection points*, which own the pins or bus, as
  ``usb_host.Port(dp, dm)`` does for USB in CircuitPython;
* a ``HostTransport`` for each device found on a host port;
* a ``DeviceTransport`` for the device attached to a device port.
"""


class TransportError(Exception):
    """The other side broke the protocol, or cannot do what was asked."""


class DeviceLost(TransportError):
    """The device stopped answering. Release anything it was holding down."""


class HostPort:
    """Host connection point."""

    def scan(self):
        """Return a list of HostTransport, not yet opened, one per device present."""
        raise NotImplementedError


class HostTransport:
    """One remote device, as seen by the host. I/O failures raise OSError."""

    location = None         # where it is, for people: an address, a port name
    vendor_id = product_id = version = 0
    report_descriptor = b""

    def open(self):
        """Reset the device, then fill in the identity and ``report_descriptor``."""
        raise NotImplementedError

    def read_input(self):
        """Next input report, starting with its ID if numbered, or None. Never waits."""
        raise NotImplementedError

    def get_report(self, report_type, report_id, length, numbered):
        """Fetch a report's payload, or None when the device has no value for it."""
        raise NotImplementedError

    def set_report(self, report_type, report_id, payload, numbered):
        raise NotImplementedError

    def write_output(self, report_id, payload, numbered):
        raise NotImplementedError

    def set_power(self, on):
        """Optional. Tell the device to wake or sleep."""

    def close(self):
        """Optional. Release what open() took."""


class DevicePort:
    """Device connection point."""

    def attach(self, hid_device):
        """Start answering as ``hid_device``; return a DeviceTransport."""
        raise NotImplementedError


class DeviceTransport:
    """The device's own end. Method names follow CircuitPython's ``usb_hid.Device``."""

    def send_report(self, report, report_id=None):
        """Queue an input report. False when the queue is full and it was not taken."""
        raise NotImplementedError

    def get_last_received_report(self, report_id=None):
        """Newest output report the host sent, once; None when there is nothing new."""
        raise NotImplementedError

    def poll(self, seconds=0):
        """Serve the bus for this long. Call it often; it may do nothing."""

    def deinit(self):
        """Release the hardware."""


def enable(hid_device, port):
    """Make ``hid_device`` available on ``port``; compare ``usb_hid.enable()``."""
    return port.attach(hid_device)
