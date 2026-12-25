# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""HID over I2C 1.0, the protocol alone: no pins, no clocks, no sleeping.

``Target`` is the device side as a byte-level state machine. A port feeds it bus events:
``bus_write_byte``, ``bus_read_byte`` and ``bus_end``. Those three may run in a
MicroPython hard interrupt, so they allocate no memory; the tests check that.

Section numbers refer to Microsoft's HID over I2C Protocol Specification 1.0.
"""

from .hid import INPUT, OUTPUT, FEATURE

# Our register numbers, the same as the example in the specification's appendix. Only
# the first has to be known in advance; a host reads the others from the HID descriptor.
REG_HID_DESCRIPTOR = 0x0001
REG_REPORT_DESCRIPTOR = 0x0002
REG_INPUT = 0x0003
REG_OUTPUT = 0x0004
REG_COMMAND = 0x0005
REG_DATA = 0x0006

HID_DESCRIPTOR_LENGTH = 30
BCD_VERSION = 0x0100

OP_RESET = 1
OP_GET_REPORT = 2
OP_SET_REPORT = 3
OP_SET_POWER = 8


def put16(buf, at, value):
    buf[at] = value & 0xFF
    buf[at + 1] = value >> 8


def get16(buf, at):
    return buf[at] | (buf[at + 1] << 8)


def command(op, report_type=0, report_id=0):
    """Command register value (section 7.1): two bytes, or three for IDs of 15 and up."""
    if report_id < 15:
        return bytes((report_type << 4 | report_id, op))
    return bytes((report_type << 4 | 15, op, report_id))


class _Store:
    """The newest value of each report of one type, held ready in wire format."""

    def __init__(self, hid, lengths):
        self.head = 3 if hid.numbered else 2
        self.ids = []
        self.bufs = []
        for rid, length in zip(hid.report_ids, lengths):
            if length:
                buf = bytearray(self.head + length)     # length field 0 = no value yet
                if hid.numbered:
                    buf[2] = rid
                self.ids.append(rid)
                self.bufs.append(buf)
        self.fresh = bytearray(len(self.ids))

    def find(self, rid):
        for i in range(len(self.ids)):
            if self.ids[i] == rid:
                return i
        return -1

    def longest(self):
        return max([len(b) for b in self.bufs] or [0])


class Target:
    """The device side.

    ``interrupt`` is called with True to assert the interrupt line and False to release
    it. ``lock`` and ``unlock`` keep the bus side out while the application side changes
    shared state; only a port whose bus side runs in an interrupt needs them.
    """

    def __init__(self, hid, queue=8, interrupt=None, lock=None, unlock=None):
        if queue < 2:
            raise ValueError("queue must be at least 2")
        self.hid = hid
        self._interrupt = interrupt
        self._lock = lock
        self._unlock = unlock
        self._input = _Store(hid, hid.in_report_lengths)
        self._output = _Store(hid, hid.out_report_lengths)
        self._feature = _Store(hid, hid.feature_report_lengths)

        self.max_input = max(2, self._input.longest())
        max_output = self._output.longest()
        d = bytearray(HID_DESCRIPTOR_LENGTH)
        for at, value in enumerate((
                HID_DESCRIPTOR_LENGTH, BCD_VERSION, len(hid.report_descriptor),
                REG_REPORT_DESCRIPTOR, REG_INPUT, self.max_input,
                REG_OUTPUT if max_output else 0, max_output, REG_COMMAND, REG_DATA,
                hid.vendor_id, hid.product_id, hid.version)):
            put16(d, 2 * at, value)
        self.descriptor = d

        # Longest write: command 2 + 3, data register 2, then the longest report.
        self._rx = bytearray(7 + max(max_output, self._feature.longest(), 2))
        self._rx_len = 0
        self._zero = bytearray(self.max_input)      # "reset done" and "nothing to say"
        # The answer to GET_REPORT for a report we do not have: as long as any we do have,
        # because a host may read its full length whatever the length field says.
        self._none = bytearray(max(self.max_input, self._feature.longest()))
        self._tx = self._zero
        self._tx_len = 0
        self._tx_at = 0
        self._tx_kind = 0           # 0 other, 1 queued input report, 2 reset sentinel
        self._selected = None       # reply that the last write chose for the next read
        self._state = 0             # 0 idle, 1 being written, 2 being read

        self._slots = [bytearray(self.max_input) for _ in range(queue)]
        self._head = 0
        self._count = 0

        self.reset_pending = False
        self.resets = 0             # the application re-sends its state when this moves
        self.asleep = False
        self.replaced = 0           # reports overwritten by newer ones, queue full
        self.bad_writes = 0

    # --- bus side: may run in a hard interrupt, must not allocate ---------------

    def bus_write_byte(self, value):
        if self._state != 1:
            if self._state == 2:
                self._finish_read()
            self._state = 1
            self._rx_len = 0
            self._selected = None
        if self._rx_len < len(self._rx):
            self._rx[self._rx_len] = value
        self._rx_len += 1

    def bus_read_byte(self):
        if self._state != 2:
            self.bus_begin_read()
        at = self._tx_at
        self._tx_at = at + 1
        return self._tx[at] if at < self._tx_len else 0

    def bus_begin_read(self):
        """Choose the reply. Ports that send whole buffers call this, then ``bus_sent``."""
        if self._state == 1:
            self._finish_write()
        self._state = 2
        self._tx_at = 0
        self._tx_kind = 0
        if self._selected is not None:
            self._tx = self._selected
            self._selected = None
        elif self.reset_pending:
            self._tx = self._zero
            self._tx_kind = 2
        elif self._count:
            self._tx = self._slots[self._head]
            self._tx_kind = 1
        else:
            self._tx = self._zero
        self._tx_len = len(self._tx)

    @property
    def reply(self):
        return self._tx

    def bus_sent(self, count):
        self._tx_at = count

    def bus_end(self):
        """A stop condition."""
        if self._state == 1:
            self._finish_write()
        elif self._state == 2:
            self._finish_read()
        self._state = 0

    def _finish_read(self):
        kind = self._tx_kind
        self._tx_kind = 0
        if kind == 2 and self._tx_at >= 2:
            self.reset_pending = False
        elif kind == 1 and self._tx_at >= get16(self._tx, 0):
            # Taken off the queue only once the host has had all of it.
            self._head = (self._head + 1) % len(self._slots)
            self._count -= 1
        self._signal()

    def _finish_write(self):
        n = self._rx_len
        self._rx_len = 0
        self._state = 0
        rx = self._rx
        if n < 2 or n > len(rx):
            self.bad_writes += 1
            return
        reg = get16(rx, 0)
        if reg == REG_HID_DESCRIPTOR:
            self._selected = self.descriptor
        elif reg == REG_REPORT_DESCRIPTOR:
            self._selected = self.hid.report_descriptor
        elif reg == REG_COMMAND and n >= 4:
            self._command(n)
        elif reg == REG_OUTPUT:
            self._accept(self._output, 0, 2, n)
        elif reg != REG_INPUT:
            self.bad_writes += 1

    def _command(self, n):
        rx = self._rx
        op = rx[3] & 0x0F
        if op == OP_RESET:
            self._head = self._count = 0
            for buf in self._input.bufs:
                buf[0] = buf[1] = 0
            self.asleep = False
            self.reset_pending = True
            self.resets += 1
            self._signal()
        elif op == OP_SET_POWER:
            self.asleep = (rx[2] & 3) == 1
        elif op == OP_GET_REPORT or op == OP_SET_REPORT:
            kind = (rx[2] >> 4) & 3
            rid = rx[2] & 0x0F
            at = 4
            if rid == 15:
                if n < 5:
                    self.bad_writes += 1
                    return
                rid = rx[4]
                at = 5
            if op == OP_GET_REPORT:
                store = self._input if kind == INPUT else (
                    self._feature if kind == FEATURE else None)
                i = -1 if store is None else store.find(rid)
                self._selected = self._none if i < 0 else store.bufs[i]
            elif n < at + 2 or get16(rx, at) != REG_DATA:
                self.bad_writes += 1
            elif kind == OUTPUT:
                self._accept(self._output, rid, at + 2, n)
            elif kind == FEATURE:
                self._accept(self._feature, rid, at + 2, n)
        # Idle and protocol commands are optional, and ignored (section 7.2).

    def _accept(self, store, rid, at, n):
        """Store the report at rx[at:n], which starts with its length field."""
        rx = self._rx
        if store.head == 3 and n > at + 2:
            rid = rx[at + 2]
        i = store.find(rid)
        if i < 0 or n - at != len(store.bufs[i]) or get16(rx, at) != n - at:
            self.bad_writes += 1
            return
        buf = store.bufs[i]
        for k in range(n - at):
            buf[k] = rx[at + k]
        store.fresh[i] = 1

    def _signal(self):
        if self._interrupt is not None:
            self._interrupt(self.reset_pending or self._count > 0)

    # --- application side -------------------------------------------------------

    def _guard(self, action, *args):
        if self._lock is None:
            return action(*args)
        self._lock()
        try:
            return action(*args)
        finally:
            self._unlock()

    def send_report(self, report, report_id=None):
        """Queue an input report.

        With the queue full, the newest waiting report of the same ID is replaced, so the
        host always ends up with the latest state and no key sticks. False means there
        was none to replace and the report was not taken: try again.
        """
        rid = self.hid.resolve_id(report_id)
        i = self._input.find(rid)
        if i < 0 or len(report) != len(self._input.bufs[i]) - self._input.head:
            raise ValueError("wrong length for input report {}".format(rid))
        return self._guard(self._enqueue, i, report)

    def _enqueue(self, i, report):
        latest = self._input.bufs[i]
        size = len(self._slots)
        slot = None
        if self._count < size:
            slot = self._slots[(self._head + self._count) % size]
            self._count += 1
        else:
            # Never the head: the host may be halfway through reading it.
            for k in range(size - 1, 0, -1):
                waiting = self._slots[(self._head + k) % size]
                if self._input.head == 2 or waiting[2] == latest[2]:
                    slot = waiting
                    self.replaced += 1
                    break
            if slot is None:
                return False
        put16(latest, 0, len(latest))
        latest[self._input.head:] = report
        slot[:len(latest)] = latest
        self._signal()
        return True

    def _take(self, store, rid, only_fresh):
        i = store.find(rid)
        if i < 0:
            raise ValueError("no such report")
        if only_fresh and not store.fresh[i]:
            return None
        store.fresh[i] = 0
        return bytes(store.bufs[i][store.head:])

    def get_last_received_report(self, report_id=None):
        return self._guard(self._take, self._output, self.hid.resolve_id(report_id), True)

    def get_feature(self, report_id=None, only_new=False):
        """A feature report's value; with ``only_new``, None unless the host set it."""
        return self._guard(
            self._take, self._feature, self.hid.resolve_id(report_id), only_new)

    def set_feature(self, value, report_id=None):
        """Set the value a host gets when it asks for this feature report."""
        i = self._feature.find(self.hid.resolve_id(report_id))
        if i < 0 or len(value) != len(self._feature.bufs[i]) - self._feature.head:
            raise ValueError("wrong length or no such feature report")
        self._guard(self._set_feature, i, value)

    def _set_feature(self, i, value):
        buf = self._feature.bufs[i]
        put16(buf, 0, len(buf))
        buf[self._feature.head:] = value

    @property
    def waiting(self):
        """Input reports the host has not read yet."""
        return self._count
