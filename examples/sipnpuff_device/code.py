# SPDX-License-Identifier: MPL-2.0
"""Sip-N-Puff as a HID keyboard over I2C (Raspberry Pi Pico 2, CircuitPython).

Uses the sensor and breath code of https://github.com/mkadie/SipNPuff unchanged: copy
hardware_config.py, pressure_sensor.py, breath_classifier.py and config.txt from its
source folder next to this file.

Wiring: GP18 = SDA, GP19 = SCL, GND. Do NOT join 3V3 when both boards have their own
supply (OIR-I2C.md section 3).
"""

import board

import usb_all_transports as uat
from breath_classifier import BreathClassifier
from hardware_config import load_config
from pressure_sensor import PressureSensor

# The mapping proposed in SipNPuff docs/STANDARDS.md. A double sip recentres the head
# pointer there; this example has no pointer.
ACTIONS = {
    "sip": uat.SELECT,
    "puff": uat.BACK,
    "double_puff": uat.AUX,
}
POLL_SECONDS = 0.005

config = load_config()
sensor = PressureSensor(config)
classifier = BreathClassifier(config)
port = uat.I2CDevicePort(scl=board.GP19, sda=board.GP18)
keyboard = uat.enable(uat.KEYBOARD, port)

print("breathe normally: measuring the baseline")
sensor.calibrate_baseline()
print("ready at I2C 0x{:02x}".format(port.address))


def tap(action):
    keyboard.send_report(uat.keyboard_report(action))
    keyboard.send_report(uat.keyboard_report())


home_sent = False
while True:
    event = classifier.poll(sensor.gauge_kpa())
    if event == "puff_repeat":          # a long puff is HOME, once
        if not home_sent:
            tap(uat.HOME)
            home_sent = True
    elif event in ACTIONS:
        tap(ACTIONS[event])
        home_sent = event == "double_puff"      # holding the second puff is not HOME
    if classifier.state == "idle":
        home_sent = False
    keyboard.poll(POLL_SECONDS)         # in place of time.sleep()
