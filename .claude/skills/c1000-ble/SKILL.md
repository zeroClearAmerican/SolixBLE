---
name: c1000-ble
description: Set up and operate an Anker SOLIX C1000 (gen 1 / A1761, firmware 1.7.x) over BLE on a Linux hub (e.g. CM3588 + a Realtek RTL8761B USB adapter) using this SolixBLE fork. Use when installing the hub's battery link, doing the one-time button pairing, reading state of charge or power metrics, or controlling AC/DC/light/display over Bluetooth.
---

# Anker SOLIX C1000 over BLE (firmware 1.7)

This fork adds firmware-1.7 support that stock SolixBLE lacks (the GCM handshake,
timestamped negotiation, and one-time button-press client binding). It is the
dependency a hub uses to read and control the C1000 locally — no cloud, no Anker
app, no account.

The helper in this directory, `connect_c1000.py`, does everything below from the
command line. Read it for the exact API calls.

## Configuration — two values, kept out of this repo

The skill needs the unit's BLE address and a client token. **Do not commit these
here** (this fork is public). They live in the hub's private config; pass them as
environment variables:

- `C1000_ADDR` — the unit's BLE MAC (find it with `scan`, below).
- `C1000_TOKEN` — a 40-hex-character client token. The device binds to it during
  pairing; keep it stable and the hub never needs the button again. For the
  NetRunner hub, the real values are recorded in the project's memory/config, not
  here.

## Hardware (reference setup)

- **Host:** CM3588 (RK3588), Linux + BlueZ.
- **Adapter:** TP-Link UB500 Plus USB Bluetooth (Realtek RTL8761BU, USB `2357:0604`,
  BT 5.3). The CM3588's four M.2 slots are M-key NVMe and stay reserved for storage.
- **Battery:** Anker SOLIX C1000, model A1761, firmware 1.7.1.

## One-time setup on the hub

1. **Kernel + firmware.** Use a FriendlyElec image on kernel 6.1 or newer. The
   RTL8761BU is supported from 5.14; its firmware ships in `linux-firmware`.
   - `uname -r` → 6.1+.
   - Plug in the adapter, then `lsusb | grep 2357:0604` (present) and
     `dmesg | grep -i 'rtl8761\|Bluetooth'` (firmware `rtl8761bu_fw.bin` loaded).
   - If the firmware line is missing: `sudo apt install --reinstall linux-firmware`
     (or copy `rtl_bt/rtl8761bu_fw.bin` + `rtl8761bu_config.bin` into
     `/lib/firmware/rtl_bt/`), then unplug/replug the dongle.
2. **BlueZ.** `sudo apt install bluez` → `sudo systemctl enable --now bluetooth`.
   Confirm with `bluetoothctl show` (`Powered: yes`). Don't pair in bluetoothctl —
   the library drives the link itself.
3. **Python env (3.11+).**
   ```
   python3 -m venv ~/c1000-venv
   ~/c1000-venv/bin/pip install "git+https://github.com/zeroClearAmerican/SolixBLE.git@c1000-fw1.7"
   ```
4. **Set the config.**
   ```
   export C1000_ADDR="XX:XX:XX:XX:XX:XX"      # from `scan`, or the hub config
   export C1000_TOKEN="<40 hex chars>"         # from the hub config
   ```
5. **Find the battery (if the address isn't known).**
   `~/c1000-venv/bin/python connect_c1000.py scan` lists nearby Anker units and
   their addresses.
6. **Pair once (button press).**
   `~/c1000-venv/bin/python connect_c1000.py status`
   - If it prints `PAIRING REQUIRED — press the C1000's phone-icon button now`,
     press that button once within the window. The device binds the token and the
     command completes. Every later run connects with no button.
   - If the token is already bound to this unit, it connects with no prompt.
7. **(Optional) run as a service.** Wrap the poller in a systemd unit running as a
   user in the `bluetooth` group so it reconnects on boot.

## Usage

```
python connect_c1000.py status              # one-shot: SoC, health, power rails
python connect_c1000.py watch 60            # live readout for N seconds
python connect_c1000.py ac on | ac off      # AC output
python connect_c1000.py dc on | dc off      # DC output
python connect_c1000.py light off|low|med|high|sos
```

In code (the shape `connect_c1000.py` uses):

```python
import os
from SolixBLE import C1000, discover_devices

addr = os.environ["C1000_ADDR"].upper()
dev = next(d for d in await discover_devices(timeout=12)
           if (d.address or "").upper() == addr)
battery = C1000(dev, client_token=os.environ["C1000_TOKEN"])
battery.add_pairing_callback(lambda: print("press the button"))
await battery.connect()
# a keep-alive poll populates the properties within ~10s
soc = battery.battery_percentage          # %
watts_out = battery.power_out             # W
await battery.turn_ac_on()
await battery.disconnect()
```

### Readable properties (once `available` is True)

`battery_percentage`, `battery_health`, `temperature`, `time_remaining`,
`ac_power_in`, `ac_power_out`, `dc_power_out`, `solar_power_in`, `power_in`,
`power_out`, `usb_c1_power`/`usb_c2_power`/`usb_a1_power`/`usb_a2_power`,
`charge_source` (none/DC-solar/AC), `ac_output`, `dc_output`, `serial_number`,
`software_version`.

### Writes (control)

`turn_ac_on`/`turn_ac_off`, `turn_dc_on`/`turn_dc_off`, `set_light_mode`,
`set_display_mode`, `turn_display_on`/`turn_display_off`, `set_display_timeout`.

## Notes and troubleshooting

- **Connect log says it "refused the plain negotiation, reopening with the
  encrypted one."** Expected on 1.7 — the path auto-selects and continues.
- **Properties read defaults / `available` is False right after connect.** The
  C1000 doesn't stream; a keep-alive poll fills the data within ~10s. Wait for
  `battery.available`, or call `get_status_update()` once.
- **`PAIRING REQUIRED` keeps repeating.** The token isn't bound — press the button
  during the window and keep `C1000_TOKEN` stable across runs.
- **Adapter missing after reboot.** Known RTL8761B quirk — unplug/replug, or
  confirm the firmware files are under `/lib/firmware/rtl_bt/`.
- **Weak/flaky link.** Aim the adapter's antenna out of the enclosure or use a
  short USB extension; the battery needs to be within ~10 m.
- **Never hard-kill the client mid-connection.** Let it `disconnect()`, or the
  battery sits holding a dead BLE link and stops advertising for a while.
