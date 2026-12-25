# User guide

> **Alpha version of the first transport layer (I2C), untested on real hardware. Hardware
> testing will happen in early January 2027.**

* **Device**: the thing a person operates, such as a Sip-N-Puff.
* **Host**: the thing being controlled, such as a Fruit Jam.
* **Port**: the connection point, which tells the library which pins or bus to use.

## 1. Wire it

| wire | Sip-N-Puff (Pico 2) | Fruit Jam STEMMA QT | usual wire colour |
|---|---|---|---|
| ground | GND | GND | black |
| data | GP18 | SDA (GPIO20) | blue |
| clock | GP19 | SCL (GPIO21) | yellow |
| 3.3 V | **leave unconnected** | 3V3 | red |

**Do not join the red wire when both boards have their own power.** Two supplies must
never meet
([OIR-I2C.md section 3](https://github.com/mkadie/Standards-For-Assistive-Devices/blob/main/standards/OIR-I2C.md#3-electrical-and-bus)).

SDA and SCL each need a pull-up resistor to 3.3 V somewhere on the bus. If CircuitPython
says *No pull up found*, add 4.7 kΩ to 10 kΩ from each line to the host's 3.3 V.

An optional fifth wire, the **interrupt**, lets a host skip polling. A host with one
device passes `interrupt=` and `addresses=(0x64,)`; the device passes `interrupt=` too.

## 2. Install it

* **CircuitPython**: copy the folder `usb_all_transports` into `lib` on the CIRCUITPY drive.
* **MicroPython 1.26 or later**: `mpremote cp -r usb_all_transports :`
* **Full Python**: `pip install .` in this folder.

| | host | device |
|---|---|---|
| CircuitPython | `busio.I2C` | boards with `i2ctarget` |
| MicroPython | `machine.I2C` | boards with `machine.I2CTarget` |
| Python on Linux | `I2CHostPort(1)` for `/dev/i2c-1` | no |
| Python with Adafruit Blinka | `board.I2C()` | no |

Windows and macOS have no I2C bus of their own; use a USB adapter that Blinka supports.

## 3. Check two boards with the bench

1. Copy [examples/bench/bench_device.py](../examples/bench/bench_device.py) to one board
   as `code.py` (CircuitPython) or `main.py` (MicroPython).
2. Copy [examples/bench/bench_host.py](../examples/bench/bench_host.py) to the other in
   the same way.
3. Open the host's serial console. It prints times and ends with `PASS` or `FAIL`.

Please add the line it prints to [MEASUREMENTS.md](MEASUREMENTS.md).

## 4. Sip-N-Puff to Fruit Jam

1. Pico 2: copy [examples/sipnpuff_device/code.py](../examples/sipnpuff_device/code.py),
   and from the `source` folder of [SipNPuff](https://github.com/mkadie/SipNPuff) the files
   `hardware_config.py`, `pressure_sensor.py`, `breath_classifier.py` and `config.txt`.
   Keep a copy of the `code.py` it replaces.
2. Fruit Jam: copy [examples/fruit_jam_host/code.py](../examples/fruit_jam_host/code.py).
3. Plug the Fruit Jam's USB-C into a computer. Breath now types:

| breath | action | key |
|---|---|---|
| sip | SELECT | Enter |
| puff | BACK | Escape |
| double puff | AUX | Tab |
| long puff | HOME | Home |

The example reads the MPX5010DP sensor only. Builds that sense sips with the LPS28 need
the pressure fusion in SipNPuff's `sip_puff_device.py`, which it does not include.

## 5. Write your own

**Actions.** `UP DOWN LEFT RIGHT SELECT BACK HOME AUX`, combined with `|`, are the eight
standard actions of
[MAPPING.md](https://github.com/mkadie/Standards-For-Assistive-Devices/blob/main/standards/MAPPING.md).
`keyboard_report(actions)` makes the report; on a host, `ActionReader` turns it back.

**Every press needs a release.** A report says what is held *now*. Send
`keyboard_report()` when nothing is.

**Other devices.** `MOUSE` is built in. For anything else, pass `HIDDevice` the arguments
you would give CircuitPython's `usb_hid.Device`. It refuses lengths that disagree with the
report descriptor.

**Product numbers.** The default 0x1209:0x0001 is a shared test number. A product needs
its own `vendor_id` and `product_id`.

**When a device goes away**, `read()` raises `DeviceLost`. Release whatever it was
holding, then `scan()` again, as the Fruit Jam example does.

**After a host resets the device**, `resets` goes up by one and waiting reports are gone.
If something is being held, send it again.

**Several devices.** Give each its own address, 0x64 to 0x67. A host looks only there
unless you pass `addresses=`: writing to an unknown chip can change its settings.

## 6. Without hardware

```python
import usb_all_transports as uat
from usb_all_transports.simulated_i2c import SimulatedI2C

bus = SimulatedI2C()
keyboard = uat.enable(uat.KEYBOARD, bus.device_port())
remote = uat.Host(uat.I2CHostPort(bus)).scan()[0]
keyboard.send_report(uat.keyboard_report(uat.UP))
print(remote.read())
```

## 7. Problems

| what you see | likely cause |
|---|---|
| `scan()` returns an empty list | wiring, no common ground, no pull-ups, another address, or the device is not calling `poll()`. Look at `host.errors` too |
| the device works, then the bus freezes | on CircuitPython the device answers only inside `poll()`: use it in place of every `time.sleep()` |
| a key repeats for ever | a release report was never sent |
| `declared report lengths ... do not match` | `HIDDevice` lengths and report descriptor disagree; the message shows both |
| `this Python cannot be an I2C device` | the board's firmware has no I2C target support |
