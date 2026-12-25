# HID over I2C in portable Python: design and analysis

*Working paper for version 0.1.0, 2026-12-25: the alpha version of the first transport
layer, untested on real hardware. Hardware testing will happen in early January 2027. Numbers in brackets refer to
[REFERENCES.md](REFERENCES.md). No result here comes from physical hardware; each is marked
calculated or simulated.*

## Abstract

Assistive input devices are often limited to hosts with USB. HID over I2C [2] carries the
same report descriptors and reports over two wires, but it is normally found in operating
systems and vendor firmware. We describe an implementation of both ends in Python that runs
unchanged on CPython, MicroPython and CircuitPython, with the transport behind a small
interface. Simulated tests pass on all three. By calculation, one keyboard poll takes
1.01 ms of bus time at 100 kHz, against 0.83 ms for the 8-byte Open Input Report. We
report what the work implies for four open questions in the assistive device standards [1].

## 1. Problem

The standards [1] require every interface to carry the same HID descriptor and report
bytes, and propose HID over I2C for I2C (HID-BASIS, open point 26). They leave open:
**(a)** use without an interrupt line; **(b)** serving HID and the Open Input Report (OIR)
at one address; **(c)** how a host learns the descriptor register; **(d)** hot-plug and
several devices on one bus.

## 2. Design

**Layers.** A transport-neutral layer (descriptions, host, device calls) rests on a contract
of four classes. Two transports implement it: HID over I2C, and an in-memory loopback that
shows the contract does not depend on I2C.

**Protocol engine.** The device is a state machine driven by three events: byte written,
byte read, stop. It holds no reference to pins or clocks. Replies are built beforehand, so
answering is a table look-up, and the event path allocates no memory, as MicroPython's hard
interrupts require [9].

**Input queue.** A report leaves the queue only after its last byte has been taken, so a
read cut short loses nothing. When the queue is full, the newest waiting report with the
same ID is overwritten. The host may miss an intermediate state but always converges on the
last one. A relative device, such as a mouse, loses motion when this happens.

**Two ways to serve the bus.** MicroPython answers from an interrupt. CircuitPython has
none for I2C targets, so the device answers from `poll()` and the clock is stretched until
it runs. The stretch is therefore bounded by the application's loop, not by the library.

## 3. Bus time (calculated)

From `tools/bus_time.py`: 9 clocks per byte including the address byte, 1 per start and
stop. Clock stretching and inter-byte gaps are excluded, so these are lower bounds.

| transaction | clocks | 100 kHz | 400 kHz | bus used at 100 reads/s, 100 kHz |
|---|---|---|---|---|
| OIR core report, 8-byte read (for comparison) | 83 | 0.83 ms | 0.21 ms | 8.3 % |
| keyboard: start-up, 65-byte report descriptor | 1128 | 11.28 ms | 2.82 ms | |
| keyboard: one input read, 10 bytes | 101 | 1.01 ms | 0.25 ms | 10.1 % |
| mouse: start-up, 52-byte report descriptor | 975 | 9.75 ms | 2.44 ms | |
| mouse: one input read, 6 bytes | 65 | 0.65 ms | 0.16 ms | 6.5 % |

Four keyboards polled 100 times a second at 100 kHz would use about 40 % of the bus. An
interrupt line removes idle polls. Start-up also includes a fixed 60 ms wait after power-on,
kept because Linux found devices that need it [4].

## 4. Verification (simulated)

The host and device code run against each other over a simulated bus.

| property | check |
|---|---|
| wire format | byte-for-byte cases written from the specification [2], and command encodings compared with Linux [4] |
| transport independence | the same four checks on I2C and loopback |
| no memory allocated on the bus path | every register and command exercised with MicroPython's heap locked; a deliberately added allocation makes it fail |
| robustness | 100,000 pseudo-random bytes in random transactions, then normal service |
| no lost or stuck reports | cut-short reads, full queue, device removed |
| 16-byte FIFO, extra read request | stand-ins that copy the behaviour read from the platforms' sources [8, 9] |

Environments: CPython 3.12.0 and 3.14.2 (Windows), MicroPython 1.29.0 and CircuitPython
11.0.1 (Linux builds; CircuitPython built with its unrelated `ringio` module switched off
because it did not compile).

**Limits.** Both ends share one author and one reading of the specification, so an error
in that reading could pass every test. An independent host (Linux `i2c-hid` or Windows) is
the necessary next check. The simulation has no electrical behaviour, timing or clock
stretching.

## 5. What this implies for the open questions

These are proposals for the standards' author, not decisions.

* **(a) No interrupt line: workable.** An idle device answers a read with length 0. The
  specification uses the same value to announce a reset, so a polling host treats 0 as "no
  report" and cannot tell a spontaneous reset from silence. A device that resets itself
  should then send its current state again.
* **(b) Both protocols at one address: not directly.** Each defines a plain read with no
  preceding write as "give me your report", so the device cannot know which is wanted. A
  device could start as OIR and change to HID once a host reads the HID descriptor
  register, which an OIR host never does. Untested. Two addresses would also work, but the
  address rules allow a device only one.
* **(c) Descriptor register.** Naming one default, 0x0001, would let hosts find devices with
  no devicetree. In simulation, a scan of an OIR device is rejected cleanly, since its
  reply is not a valid HID descriptor.
* **(d) Hot-plug.** Three failed reads in a row are treated as removal, and the host scans
  the address block again. Several devices can share the bus by polling; the host port
  supports an interrupt line for one device only.

## 6. Planned measurements

1. Round-trip time and errors, Pico 2 to Fruit Jam, 100 and 400 kHz (`examples/bench`).
2. Clock stretching with a logic analyser, against the limits of 10 ms [2] and 1 ms [1].
   The Sip-N-Puff's earlier firmware stretched 5 to 15 ms [11].
3. The same device on Linux `i2c-hid`, unmodified.
4. Breath to key press, for people who use sip-and-puff, compared with USB.
