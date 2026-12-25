# SPDX-License-Identifier: MPL-2.0
"""Every check that needs no hardware. Runs under pytest, or directly on MicroPython and
CircuitPython: ``micropython tests/test_all.py``."""

import sys

sys.path.insert(0, __file__.rsplit("/", 2)[0] if __file__.count("/") > 1 else ".")

import usb_all_transports as uat
from usb_all_transports import hid_over_i2c as proto
from usb_all_transports.loopback import Loopback
from usb_all_transports.simulated_i2c import SimulatedI2C, SimulatedLine

# Two input IDs (one of them 15 or more), an output and a feature report.
COMPLEX = uat.HIDDevice(
    report_descriptor=bytes((
        0x06, 0x00, 0xFF, 0x09, 0x01, 0xA1, 0x01, 0x75, 0x08, 0x15, 0x00, 0x26, 0xFF, 0x00,
        0x85, 0x01, 0x95, 0x03, 0x09, 0x01, 0x81, 0x02,
        0x95, 0x02, 0x09, 0x02, 0x91, 0x02,
        0x85, 0x20, 0x95, 0x05, 0x09, 0x03, 0x81, 0x02,
        0x95, 0x28, 0x09, 0x04, 0xB1, 0x02, 0xC0)),
    usage_page=0xFF00, usage=1, report_ids=(1, 0x20), in_report_lengths=(3, 5),
    out_report_lengths=(2, 0), feature_report_lengths=(0, 40))


class Skip(Exception):
    pass


def skip(why):
    if "pytest" in sys.modules:
        sys.modules["pytest"].skip(why)
    raise Skip(why)


def raises(kind, call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except kind:
        return True
    raise AssertionError("expected {}".format(kind))


def i2c_link(hid, **kwargs):
    bus = SimulatedI2C()
    return uat.enable(hid, bus.device_port(**kwargs)), uat.Host(uat.I2CHostPort(bus)), bus


def links(hid):
    """The same device on every transport: a new transport is added here."""
    device, host, _ = i2c_link(hid)
    yield "i2c", device, host
    link = Loopback()
    device = uat.enable(hid, link)
    yield "loopback", device, uat.Host(link)


# --- Every transport -------------------------------------------------------------

def test_transport_keyboard():
    for name, device, host in links(uat.KEYBOARD):
        remote, = host.scan()
        assert host.errors == [], name
        assert (remote.vendor_id, remote.product_id) == (0x1209, 1), name
        assert remote.usages == [(1, 6)], name
        assert remote.report_descriptor == uat.KEYBOARD.report_descriptor, name
        assert device.resets == 1, name
        assert remote.read() is None, name
        down = uat.keyboard_report(uat.SELECT)
        up = uat.keyboard_report()
        assert device.send_report(down) and device.send_report(up), name
        assert remote.read() == (0, down), name
        assert remote.read() == (0, up), name
        assert remote.read() is None, name
        assert remote.get_input() == up, name
        assert device.get_last_received_report() is None, name
        remote.write(b"\x02")
        assert device.get_last_received_report() == b"\x02", name
        assert device.get_last_received_report() is None, name


def test_transport_numbered_reports_and_features():
    value = bytes(range(40))
    for name, device, host in links(COMPLEX):
        device.set_feature(value, 0x20)
        remote, = host.scan()
        assert remote.numbered, name
        device.send_report(b"\x01\x02\x03", 1)
        device.send_report(b"abcde", 0x20)
        assert remote.read() == (1, b"\x01\x02\x03"), name
        assert remote.read() == (0x20, b"abcde"), name
        assert remote.get_input(0x20) == b"abcde", name
        assert remote.get_feature(0x20) == value, name
        assert device.get_feature(0x20, only_new=True) is None, name
        remote.set_feature(value[::-1] if sys.implementation.name == "cpython"
                           else bytes(reversed(value)), 0x20)
        assert device.get_feature(0x20, only_new=True) == bytes(reversed(value)), name
        remote.write(b"\x07\x08", 1)
        assert device.get_last_received_report(1) == b"\x07\x08", name


def test_transport_mistakes_are_refused():
    for name, device, host in links(COMPLEX):
        remote, = host.scan()
        raises(ValueError, device.send_report, b"abc")              # which ID?
        raises(ValueError, device.send_report, b"abc", 9)
        raises(ValueError, device.send_report, b"too long", 1)
        raises(ValueError, remote.write, b"\x01", 1)
        raises(ValueError, remote.get_feature, 1)


def test_transport_device_lost():
    for name, device, host in links(uat.KEYBOARD):
        remote, = host.scan()
        device.deinit()
        assert remote.read() is None and remote.read() is None, name
        raises(uat.DeviceLost, remote.read)
        assert host.scan() == [], name


# --- HID descriptions ------------------------------------------------------------

def test_descriptors():
    lengths, usages = uat.parse_report_descriptor(uat.MOUSE.report_descriptor)
    assert lengths == {(uat.INPUT, 0): 4} and usages == [(1, 2)]
    for cut in range(1, len(uat.KEYBOARD.report_descriptor)):
        raises(ValueError, uat.parse_report_descriptor,
               uat.KEYBOARD.report_descriptor[:cut])
    raises(ValueError, uat.HIDDevice, report_descriptor=uat.MOUSE.report_descriptor,
           usage_page=1, usage=2, report_ids=(0,), in_report_lengths=(5,),
           out_report_lengths=(0,))


def test_actions():
    reader = uat.ActionReader()
    assert uat.keyboard_report(uat.UP) == b"\x00\x00\x52\x00\x00\x00\x00\x00"
    assert reader.update(uat.keyboard_report(uat.UP | uat.AUX)) == uat.UP | uat.AUX
    assert reader.update(uat.keyboard_report(uat.UP)) == 0
    assert reader.held == uat.UP and reader.released == uat.AUX
    reader.update(None)
    assert reader.held == 0 and reader.released == uat.UP
    assert reader.names(uat.BACK | uat.HOME) == ["BACK", "HOME"]
    raises(ValueError, uat.keyboard_report, 0xFF)


# --- HID over I2C, byte for byte --------------------------------------------------

def test_i2c_wire_format():
    device, _, bus = i2c_link(COMPLEX)
    a = uat.i2c.DEFAULT_ADDRESS
    bus.writeto(a, b"\x01\x00", False)
    d = bus.readfrom(a, 30)
    fields = [proto.get16(d, i) for i in range(0, 30, 2)]
    # input 2+1+5; output 2+1+2
    assert fields == [30, 0x0100, len(COMPLEX.report_descriptor), 2, 3, 8, 4, 5, 5, 6,
                      0x1209, 1, 0x0100, 0, 0], fields
    # A register is also accepted with a stop before the read, once.
    bus.writeto(a, b"\x01\x00")
    assert bus.readfrom(a, 30) == d
    assert bus.readfrom(a, 8) == bytes(8)
    # RESET, then the 0x0000 sentinel
    device.send_report(b"abc", 1)
    bus.writeto(a, b"\x05\x00\x00\x01")
    assert device.target.reset_pending and device.target.waiting == 0
    assert bus.readfrom(a, 8) == bytes(8)
    assert not device.target.reset_pending
    # An input report: length counts itself and the ID; the rest is padding
    device.send_report(b"abc", 1)
    assert bus.readfrom(a, 8) == b"\x06\x00\x01abc\x00\x00"
    # GET_REPORT(input, 0x20) uses the third command byte; no value yet: length 0
    ask = b"\x05\x00\x1f\x02\x20\x06\x00"
    bus.writeto(a, ask, False)
    assert bus.readfrom(a, 8)[:2] == b"\x00\x00"
    device.send_report(b"vwxyz", 0x20)
    bus.writeto(a, ask, False)
    assert bus.readfrom(a, 8) == b"\x08\x00\x20vwxyz"
    # SET_REPORT(output, 1), and the same through the output register
    bus.writeto(a, b"\x05\x00\x21\x03\x06\x00\x05\x00\x01hi")
    assert device.get_last_received_report(1) == b"hi"
    bus.writeto(a, b"\x04\x00\x05\x00\x01yo")
    assert device.get_last_received_report(1) == b"yo"
    # SET_POWER
    bus.writeto(a, b"\x05\x00\x01\x08")
    assert device.target.asleep
    bus.writeto(a, b"\x05\x00\x00\x08")
    assert not device.target.asleep


def test_i2c_specification_example():
    """The commands exactly as Linux's i2c-hid encodes them."""
    assert proto.command(proto.OP_RESET) == b"\x00\x01"
    assert proto.command(proto.OP_SET_POWER, 0, 1) == b"\x01\x08"
    assert proto.command(proto.OP_GET_REPORT, uat.FEATURE, 14) == b"\x3e\x02"
    assert proto.command(proto.OP_GET_REPORT, uat.FEATURE, 15) == b"\x3f\x02\x0f"


def test_i2c_cut_short_read_keeps_the_report():
    device, host, bus = i2c_link(uat.KEYBOARD)
    host.scan()
    report = uat.keyboard_report(uat.DOWN)
    device.send_report(report)
    bus.readfrom(0x64, 5)
    assert device.target.waiting == 1
    assert bus.readfrom(0x64, 10)[2:] == report
    assert device.target.waiting == 0


def test_i2c_full_queue_never_sticks_a_key():
    device, host, bus = i2c_link(COMPLEX, queue=2)
    remote, = host.scan()
    assert device.send_report(b"aaa", 1) and device.send_report(b"bbb", 1)
    assert device.send_report(b"ccc", 1)                    # replaces bbb
    assert not device.send_report(b"eeeee", 0x20)           # nothing of its own to replace
    assert device.target.replaced == 1
    assert remote.read() == (1, b"aaa") and remote.read() == (1, b"ccc")
    assert device.send_report(b"eeeee", 0x20)
    raises(ValueError, i2c_link, COMPLEX, queue=1)


def test_i2c_interrupt_line():
    line = SimulatedLine()
    bus = SimulatedI2C()
    device = uat.enable(uat.KEYBOARD, bus.device_port(interrupt=line))
    raises(ValueError, uat.I2CHostPort, bus, line)
    remote, = uat.Host(uat.I2CHostPort(bus, line, (0x64,))).scan()
    assert remote.transport.reset_confirmed
    assert line.value
    bus.log = []
    assert remote.read() is None and bus.log == []              # no bus traffic
    device.send_report(uat.keyboard_report(uat.UP))
    device.send_report(uat.keyboard_report())
    assert not line.value
    remote.read()
    assert not line.value                                       # one more waits
    remote.read()
    assert line.value


def test_i2c_scan_ignores_other_chips():
    class OpenInputReport:
        """An OIR version 2 device: any read returns its 8-byte core report."""
        def __init__(self):
            self.at = 0
        def bus_write_byte(self, value):
            pass
        def bus_read_byte(self):
            self.at += 1
            return b"\x20\x01\x01\x00\x00\x00\x00\x00"[(self.at - 1) % 8]
        def bus_end(self):
            self.at = 0
    bus = SimulatedI2C()
    bus.log = []
    bus.targets[0x64] = OpenInputReport()
    uat.enable(uat.MOUSE, bus.device_port(0x66))
    found = uat.Host(uat.I2CHostPort(bus)).scan()
    assert [r.location for r in found] == ["I2C 0x66"]
    assert set(entry[0] for entry in bus.log) == {0x64, 0x66}


def test_i2c_noise_does_no_harm():
    """100,000 random bytes in random transactions, then the device still works."""
    device, host, bus = i2c_link(COMPLEX)
    seed = 12345
    sent = 0
    while sent < 100000:
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        n = (seed >> 16) % 60
        data = bytearray(n)
        for i in range(n):
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            data[i] = seed >> 16 & 0xFF
        if n > 1 and seed & 0x30000:        # often a real register, to get further in
            data[0] = data[0] % 7
            data[1] = 0
        bus.writeto(0x64, data, bool(seed & 0x40000))
        bus.readfrom(0x64, (seed >> 20) % 50)
        sent += n + 1
    remote, = host.scan()
    device.send_report(b"abc", 1)
    assert remote.read() == (1, b"abc")


def test_i2c_bus_side_allocates_nothing():
    """Needed for MicroPython's hard interrupts. Checked for real only there."""
    try:
        from micropython import heap_lock, heap_unlock
    except ImportError:
        skip("needs micropython.heap_lock")
    device, _, _ = i2c_link(COMPLEX, interrupt=SimulatedLine())
    target = device.target
    device.set_feature(bytes(40), 0x20)
    device.send_report(b"abc", 1)
    writes = (b"\x01\x00", b"\x02\x00", b"\x03\x00", b"\x05\x00\x1f\x02\x20\x06\x00",
              b"\x05\x00\x3f\x02\x20\x06\x00", b"\x05\x00\x21\x03\x06\x00\x05\x00\x01hi",
              b"\x04\x00\x05\x00\x01yo", b"\x05\x00\x01\x08", b"\x05\x00\x00\x01", b"\x99")
    w = i = 0
    heap_lock()
    try:
        while w < len(writes):
            i = 0
            while i < len(writes[w]):
                target.bus_write_byte(writes[w][i])
                i += 1
            i = 0
            while i < 45:
                target.bus_read_byte()
                i += 1
            target.bus_end()
            w += 1
    finally:
        heap_unlock()


# --- Bus adapters -----------------------------------------------------------------

def test_i2c_busio_adapter():
    class Busio:
        """The parts of CircuitPython's busio.I2C that a host uses."""
        def __init__(self, bus):
            self.bus = bus
            self.locked = False
        def try_lock(self):
            assert not self.locked
            self.locked = True
            return True
        def unlock(self):
            self.locked = False
        def writeto(self, address, data):
            assert self.locked
            self.bus.writeto(address, data)
        def readfrom_into(self, address, buf):
            assert self.locked
            buf[:] = self.bus.readfrom(address, len(buf))
        def writeto_then_readfrom(self, address, out, buf):
            assert self.locked
            self.bus.writeto(address, out, False)
            buf[:] = self.bus.readfrom(address, len(buf))
    bus = SimulatedI2C()
    device = uat.enable(COMPLEX, bus.device_port())
    busio = Busio(bus)
    remote, = uat.Host(uat.I2CHostPort(busio)).scan()
    device.send_report(b"abc", 1)
    assert remote.read() == (1, b"abc")
    device.deinit()
    remote.read()
    assert not busio.locked         # an error must not leave the bus locked


def test_i2c_linux_adapter():
    if sys.implementation.name != "cpython":
        skip("full Python only")
    from usb_all_transports.linux_i2c import LinuxI2C
    bus = SimulatedI2C()

    def ioctl(_, request, transfer):
        assert request == 0x0707
        for k in range(transfer.nmsgs):
            m = transfer.msgs[k]
            last = k == transfer.nmsgs - 1
            if m.flags:
                for i, value in enumerate(bus.readfrom(m.addr, m.len, last)):
                    m.buf[i] = value
            else:
                bus.writeto(m.addr, m.buf[:m.len], last)
    device = uat.enable(COMPLEX, bus.device_port())
    remote, = uat.Host(uat.I2CHostPort(LinuxI2C(1, ioctl))).scan()
    device.send_report(b"\x00b\x00", 1)
    assert remote.read() == (1, b"\x00b\x00")
    device.set_feature(bytes(40), 0x20)
    assert remote.get_feature(0x20) == bytes(40)


# --- Device ports, with a stand-in for the board's own module -----------------------

class _Stub:
    pass


def test_i2c_circuitpython_device_port():
    """The FIFO of the RP2350 takes 16 bytes at a time; replies must still be whole."""
    import time
    state = _Stub()
    state.requests = []

    class Request:
        def __init__(self, data=None, wanted=0):
            self.is_read = data is None
            self.data = data
            self.wanted = wanted
            self.got = b""
        def __enter__(self):
            return self
        def __exit__(self, *_):
            pass
        def read(self):
            return bytearray(self.data)
        def write(self, buf):
            take = min(len(buf), 16, self.wanted - len(self.got))
            self.got += bytes(buf[:take])
            return take

    class I2CTarget:
        def __init__(self, scl, sda, addresses):
            state.args = scl, sda, addresses
        def request(self, *, timeout=-1):
            return state.requests.pop(0) if state.requests else None
        def deinit(self):
            state.args = None

    module = _Stub()
    module.I2CTarget = I2CTarget
    saved = sys.modules.get("i2ctarget")
    sys.modules["i2ctarget"] = module
    if not hasattr(time, "monotonic"):
        del sys.modules["i2ctarget"]
        skip("CircuitPython code: needs time.monotonic")
    try:
        device = uat.enable(uat.KEYBOARD, uat.I2CDevicePort("SCL", "SDA"))
        assert state.args == ("SCL", "SDA", (0x64,))
        whole = Request(wanted=30)
        partial = Request(wanted=4)
        state.requests = [Request(b"\x01\x00"), whole, Request(b"\x01\x00"), partial]
        device.poll()
        assert whole.got == bytes(device.target.descriptor)
        assert partial.got == whole.got[:4]
        report = uat.keyboard_report(uat.LEFT)
        device.send_report(report)
        cut, full = Request(wanted=3), Request(wanted=10)
        state.requests = [cut]
        device.poll()
        assert device.target.waiting == 1
        state.requests = [full]
        device.poll()
        assert full.got[2:] == report and device.target.waiting == 0
        device.deinit()
    finally:
        del sys.modules["i2ctarget"]
        if saved:
            sys.modules["i2ctarget"] = saved


def test_i2c_micropython_device_port():
    """Events as MicroPython's RP2 port raises them, one at a time, including the extra
    read request it makes after the host has refused the last byte."""
    state = _Stub()

    class I2CTarget:
        IRQ_READ_REQ, IRQ_WRITE_REQ, IRQ_END_READ, IRQ_END_WRITE = 1, 2, 4, 8
        def __init__(self, i2c_id, address, scl, sda):
            state.args = i2c_id, address, scl, sda
            state.i2c = self
            self.fifo = bytearray()
        def irq(self, handler, trigger, hard):
            assert hard and trigger == 15
            self.handler = handler
            return self
        def flags(self):
            return self.now
        def event(self, flag):
            self.now = flag
            self.handler(self)
        def readinto(self, buf):
            if not self.fifo:
                return 0
            buf[0] = self.fifo[0]
            self.fifo = self.fifo[1:]
            return 1
        def write(self, buf):
            self.out.append(buf[0])
            return 1
        def controller_write(self, data, stop=True):
            for value in data:
                self.fifo = self.fifo + bytes((value,))
                self.event(self.IRQ_WRITE_REQ)
            if stop:
                self.event(self.IRQ_END_WRITE)
        def controller_read(self, count):
            self.out = []
            for _ in range(count + 1):          # the extra request
                self.event(self.IRQ_READ_REQ)
            self.event(self.IRQ_END_READ)
            return bytes(self.out[:count])
        def deinit(self):
            pass

    if sys.implementation.name != "cpython":
        skip("replaces the machine module: full Python only")
    module = _Stub()
    module.I2CTarget = I2CTarget
    module.disable_irq = lambda: 1
    module.enable_irq = lambda saved: None
    sys.modules["machine"] = module
    try:
        device = uat.enable(uat.KEYBOARD, uat.I2CDevicePort("SCL", "SDA", i2c_id=1))
        assert state.args == (1, 0x64, "SCL", "SDA")
        state.i2c.controller_write(b"\x01\x00", stop=False)
        assert state.i2c.controller_read(30) == bytes(device.target.descriptor)
        first, second = uat.keyboard_report(uat.UP), uat.keyboard_report()
        device.send_report(first)
        device.send_report(second)
        assert state.i2c.controller_read(10)[2:] == first
        assert state.i2c.controller_read(10)[2:] == second
        assert state.i2c.controller_read(10) == bytes(10)
        state.i2c.controller_write(b"\x04\x00\x03\x00\x05")
        assert device.get_last_received_report() == b"\x05"
    finally:
        del sys.modules["machine"]


def test_bench_in_simulation():
    """The hardware bench of examples/bench, both ends, on the simulated bus."""
    sys.path.insert(0, "examples/bench")
    import bench_device
    import bench_host
    bus = SimulatedI2C()
    device = uat.enable(uat.KEYBOARD, bus.device_port())
    result = bench_host.run(uat.I2CHostPort(bus), rounds=50,
                            between=lambda: bench_device.step(device))
    assert result["answered"] == 50 and result["wrong"] == 0


def main():
    failed = skipped = 0
    names = sorted(n for n in globals() if n.startswith("test_"))
    for name in names:
        try:
            globals()[name]()
            print("ok   ", name)
        except Skip as e:
            skipped += 1
            print("skip ", name, "-", e)
        except Exception as e:
            failed += 1
            print("FAIL ", name)
            if hasattr(sys, "print_exception"):
                sys.print_exception(e)
            else:
                import traceback
                traceback.print_exception(e)
    print("{} passed, {} skipped, {} failed on {} {}".format(
        len(names) - failed - skipped, skipped, failed, sys.implementation.name, sys.version))
    return failed


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
