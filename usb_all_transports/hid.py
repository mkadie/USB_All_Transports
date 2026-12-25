# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""HID descriptions, independent of any transport.

``HIDDevice`` takes the same arguments as CircuitPython's ``usb_hid.Device`` so one
description can serve both. Unlike CircuitPython it checks the declared lengths against
the report descriptor, because a mismatch is hard to find once it is on a wire.
"""

# Report types, as numbered by HID over I2C (and by USB GET_REPORT)
INPUT = 1
OUTPUT = 2
FEATURE = 3


def parse_report_descriptor(desc):
    """Return ``(lengths, usages)`` for a HID report descriptor.

    ``lengths`` maps ``(report_type, report_id)`` to the payload length in bytes, without
    the report ID. ``usages`` lists ``(usage_page, usage)`` of each top-level collection.
    Raises ValueError when the descriptor is malformed.
    """
    bits = {}
    usages = []
    page = size = count = report_id = depth = 0
    stack = []
    usage = None
    i = 0
    n = len(desc)
    while i < n:
        prefix = desc[i]
        if prefix == 0xFE:                      # long item: no meaning is defined, skip
            if i + 1 >= n or i + 3 + desc[i + 1] > n:
                raise ValueError("report descriptor is cut short")
            i += 3 + desc[i + 1]
            continue
        width = (0, 1, 2, 4)[prefix & 3]
        if i + 1 + width > n:
            raise ValueError("report descriptor is cut short")
        value = 0
        for k in range(width):
            value |= desc[i + 1 + k] << (8 * k)
        i += 1 + width
        tag = prefix & 0xFC
        if tag == 0x04:
            page = value
        elif tag == 0x74:
            size = value
        elif tag == 0x94:
            count = value
        elif tag == 0x84:
            if not 1 <= value <= 255:
                raise ValueError("report ID must be 1 to 255")
            report_id = value
        elif tag == 0xA4:
            stack.append((page, size, count, report_id))
        elif tag == 0xB4:
            if not stack:
                raise ValueError("Pop without Push")
            page, size, count, report_id = stack.pop()
        elif tag == 0x08:
            if usage is None:
                usage = (value >> 16, value & 0xFFFF) if width == 4 else (page, value)
        elif tag == 0xA0:
            if depth == 0:
                usages.append(usage or (page, 0))
            depth += 1
            usage = None
        elif tag == 0xC0:
            depth -= 1
            if depth < 0:
                raise ValueError("End Collection without Collection")
            usage = None
        elif tag in (0x80, 0x90, 0xB0):
            kind = {0x80: INPUT, 0x90: OUTPUT, 0xB0: FEATURE}[tag]
            key = (kind, report_id)
            bits[key] = bits.get(key, 0) + size * count
            usage = None
    if depth:
        raise ValueError("Collection is not closed")
    if not usages:
        raise ValueError("no top-level collection")
    ids = set(k[1] for k in bits)
    if 0 in ids and len(ids) > 1:
        raise ValueError("some reports have an ID and some have none")
    return {k: (v + 7) // 8 for k, v in bits.items()}, usages


class HIDDevice:
    """What a device is: its report descriptor and the lengths of its reports.

    Lengths are per entry of ``report_ids``, without the report ID byte; 0 means the ID
    has no report of that type. Use ``report_ids=(0,)`` when the descriptor has no IDs.
    """

    def __init__(self, *, report_descriptor, usage_page, usage, report_ids,
                 in_report_lengths, out_report_lengths, feature_report_lengths=None,
                 vendor_id=0x1209, product_id=0x0001, version=0x0100):
        self.report_descriptor = bytes(report_descriptor)
        self.usage_page = usage_page
        self.usage = usage
        self.report_ids = tuple(report_ids)
        self.in_report_lengths = tuple(in_report_lengths)
        self.out_report_lengths = tuple(out_report_lengths)
        self.feature_report_lengths = tuple(
            feature_report_lengths or (0,) * len(self.report_ids))
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.version = version
        if not vendor_id:
            raise ValueError("vendor_id must not be 0")
        self._check()

    def _check(self):
        found, _ = parse_report_descriptor(self.report_descriptor)
        declared = {}
        for kind, lengths in ((INPUT, self.in_report_lengths),
                              (OUTPUT, self.out_report_lengths),
                              (FEATURE, self.feature_report_lengths)):
            if len(lengths) != len(self.report_ids):
                raise ValueError("report_ids and report lengths differ in number")
            for rid, length in zip(self.report_ids, lengths):
                if length:
                    declared[(kind, rid)] = length
        if declared != found:
            raise ValueError("declared report lengths {} do not match the descriptor {}"
                             .format(declared, found))

    @property
    def numbered(self):
        """True when reports carry a report ID byte."""
        return self.report_ids != (0,)

    def resolve_id(self, report_id):
        """The report ID to use; None is allowed when there is only one."""
        if report_id is None:
            if len(self.report_ids) != 1:
                raise ValueError("report_id is needed: the device has several")
            return self.report_ids[0]
        if report_id not in self.report_ids:
            raise ValueError("unknown report ID {}".format(report_id))
        return report_id


# The boot keyboard of HID 1.11 appendix B, with its LED output report and no report ID.
KEYBOARD = HIDDevice(
    report_descriptor=bytes((
        0x05, 0x01, 0x09, 0x06, 0xA1, 0x01,              # Generic Desktop, Keyboard
        0x05, 0x07, 0x19, 0xE0, 0x29, 0xE7,              # modifiers
        0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x08, 0x81, 0x02,
        0x95, 0x01, 0x75, 0x08, 0x81, 0x01,              # reserved byte
        0x95, 0x05, 0x75, 0x01, 0x05, 0x08, 0x19, 0x01, 0x29, 0x05, 0x91, 0x02,  # LEDs
        0x95, 0x01, 0x75, 0x03, 0x91, 0x01,
        0x95, 0x06, 0x75, 0x08, 0x15, 0x00, 0x26, 0xFF, 0x00,                    # keys
        0x05, 0x07, 0x19, 0x00, 0x2A, 0xFF, 0x00, 0x81, 0x00,
        0xC0)),
    usage_page=0x01, usage=0x06, report_ids=(0,),
    in_report_lengths=(8,), out_report_lengths=(1,))

# Three buttons, then relative X, Y and wheel, one signed byte each.
MOUSE = HIDDevice(
    report_descriptor=bytes((
        0x05, 0x01, 0x09, 0x02, 0xA1, 0x01, 0x09, 0x01, 0xA1, 0x00,
        0x05, 0x09, 0x19, 0x01, 0x29, 0x03, 0x15, 0x00, 0x25, 0x01,
        0x95, 0x03, 0x75, 0x01, 0x81, 0x02, 0x95, 0x01, 0x75, 0x05, 0x81, 0x01,
        0x05, 0x01, 0x09, 0x30, 0x09, 0x31, 0x09, 0x38, 0x15, 0x81, 0x25, 0x7F,
        0x75, 0x08, 0x95, 0x03, 0x81, 0x06, 0xC0, 0xC0)),
    usage_page=0x01, usage=0x02, report_ids=(0,),
    in_report_lengths=(4,), out_report_lengths=(0,), product_id=0x0002)
