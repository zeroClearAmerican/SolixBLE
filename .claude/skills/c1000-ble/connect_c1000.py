#!/usr/bin/env python3
"""Set up, read, and control an Anker SOLIX C1000 (fw 1.7) over BLE.

Uses this SolixBLE fork's firmware-1.7 support. Configuration comes from the
environment so no device identifiers or tokens live in the repo:

    C1000_ADDR   BLE MAC of the unit (find it with `scan`)
    C1000_TOKEN  40-hex client token the device binds to (press the button once)

Commands:
    scan                 list nearby Anker units and their addresses
    status               connect, print SoC + power rails, disconnect
    watch [seconds]      live readout (default 60s)
    ac on | ac off       AC output on/off
    dc on | dc off       DC output on/off
    light off|low|med|high|sos
"""

from __future__ import annotations

import asyncio
import os
import sys

from SolixBLE import C1000, discover_devices
from SolixBLE.states import LightStatus

LIGHT = {
    "off": LightStatus.OFF,
    "low": LightStatus.LOW,
    "med": LightStatus.MEDIUM,
    "high": LightStatus.HIGH,
    "sos": LightStatus.SOS,
}


def _addr() -> str:
    addr = os.environ.get("C1000_ADDR", "").upper()
    if not addr:
        sys.exit("Set C1000_ADDR to the unit's BLE MAC (run `scan` to find it).")
    return addr


def _token() -> str:
    tok = os.environ.get("C1000_TOKEN", "")
    if not tok:
        sys.exit("Set C1000_TOKEN to the unit's 40-hex client token.")
    return tok


async def _find():
    addr = _addr()
    dev = next(
        (d for d in await discover_devices(timeout=12) if (d.address or "").upper() == addr),
        None,
    )
    if dev is None:
        sys.exit(f"{addr} not found. Is the battery on and in range?")
    return dev


async def _connected():
    """Connect and return an available device, or exit with a clear reason."""
    battery = C1000(await _find(), client_token=_token())
    battery.add_pairing_callback(
        lambda: print(">>> PAIRING REQUIRED — press the C1000's phone-icon button now <<<")
    )
    if not await battery.connect(max_attempts=3) or not battery.negotiated:
        sys.exit("Could not negotiate a session.")
    if battery.pairing_required:
        await battery.disconnect()
        sys.exit("Pairing not confirmed — press the button during the window and retry.")
    for _ in range(20):
        if battery.available:
            break
        await asyncio.sleep(1)
    return battery


def _print_status(b: C1000) -> None:
    print(f"  battery:        {b.battery_percentage}%  (health {b.battery_health}%)")
    print(f"  charge source:  {b.charge_source.name}")
    print(f"  power in/out:   {b.power_in} W / {b.power_out} W")
    print(f"  AC in/out:      {b.ac_power_in} W / {b.ac_power_out} W")
    print(f"  DC out:         {b.dc_power_out} W   solar/DC in: {b.solar_power_in} W")
    print(f"  temperature:    {b.temperature} C    time left: {b.time_remaining} h")
    print(f"  firmware:       {b.software_version}   serial: {b.serial_number}")


async def cmd_scan() -> None:
    devices = await discover_devices(timeout=12)
    anker = [(d.address, d.name) for d in devices if d.name and "C1000" in d.name]
    if not anker:
        print("No Anker C1000 units seen. Is the battery on and advertising?")
    for addr, name in anker:
        print(f"  {addr}  {name}")


async def cmd_status() -> None:
    b = await _connected()
    try:
        _print_status(b)
    finally:
        await b.disconnect()


async def cmd_watch(seconds: int) -> None:
    b = await _connected()
    try:
        t0 = asyncio.get_event_loop().time()
        last = None
        while asyncio.get_event_loop().time() - t0 < seconds:
            if b.last_update != last:
                print(f"[t+{int(asyncio.get_event_loop().time() - t0)}s]")
                _print_status(b)
                last = b.last_update
            await asyncio.sleep(1)
    finally:
        await b.disconnect()


async def cmd_set(kind: str, arg: str) -> None:
    b = await _connected()
    try:
        if kind == "ac":
            await (b.turn_ac_on() if arg == "on" else b.turn_ac_off())
        elif kind == "dc":
            await (b.turn_dc_on() if arg == "on" else b.turn_dc_off())
        elif kind == "light":
            await b.set_light_mode(LIGHT[arg])
        print(f"{kind} -> {arg}  (ack received)")
    finally:
        await b.disconnect()


def main() -> None:
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    cmd = args[0]
    if cmd == "scan":
        asyncio.run(cmd_scan())
    elif cmd == "status":
        asyncio.run(cmd_status())
    elif cmd == "watch":
        asyncio.run(cmd_watch(int(args[1]) if len(args) > 1 else 60))
    elif cmd in ("ac", "dc") and len(args) > 1 and args[1] in ("on", "off"):
        asyncio.run(cmd_set(cmd, args[1]))
    elif cmd == "light" and len(args) > 1 and args[1] in LIGHT:
        asyncio.run(cmd_set("light", args[1]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
