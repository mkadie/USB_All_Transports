# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""I2C host access on Linux with full Python, through ``/dev/i2c-N``. No packages needed."""

import ctypes

_I2C_RDWR = 0x0707
_READ = 0x0001


class _Message(ctypes.Structure):
    _fields_ = [("addr", ctypes.c_uint16), ("flags", ctypes.c_uint16),
                ("len", ctypes.c_uint16), ("buf", ctypes.POINTER(ctypes.c_char))]


class _Transfer(ctypes.Structure):
    _fields_ = [("msgs", ctypes.POINTER(_Message)), ("nmsgs", ctypes.c_uint32)]


class LinuxI2C:
    """``bus`` is a number, or a path such as ``/dev/i2c-1``."""

    def __init__(self, bus, ioctl=None):
        if ioctl is None:
            from fcntl import ioctl
            path = bus if isinstance(bus, str) else "/dev/i2c-{}".format(bus)
            self._file = open(path, "r+b", buffering=0)
        else:
            self._file = None       # tests supply their own ioctl
        self._ioctl = ioctl

    def _transfer(self, address, *messages):
        array = (_Message * len(messages))(*[
            _Message(address, flags, len(buf),
                     ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
            for flags, buf in messages])
        self._ioctl(self._file, _I2C_RDWR, _Transfer(array, len(messages)))

    def write(self, address, data):
        self._transfer(address, (0, _buffer(data)))

    def read(self, address, count):
        buf = ctypes.create_string_buffer(count)
        self._transfer(address, (_READ, buf))
        return buf.raw

    def write_then_read(self, address, data, count):
        buf = ctypes.create_string_buffer(count)
        self._transfer(address, (0, _buffer(data)), (_READ, buf))
        return buf.raw

    def close(self):
        if self._file is not None:
            self._file.close()


def _buffer(data):
    return ctypes.create_string_buffer(bytes(data), len(data))
