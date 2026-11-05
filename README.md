# GT PSP Forza-style chase cam

A cheat that turns Gran Turismo (PSP, **UCUS-98632 v2.00**) into a more dynamic, Forza-like chase camera:

- **Position:** 1.55 m high, 4.0 m behind the car, tilted 5° down
- **Speed-based FOV:** 50° standing still, widening to 70° at speed, easing back when you slow down
- **Corner swing:** the camera lags into the inside of turns (up to ~7°), building up with speed

Works in PPSSPP and on a real PSP (tested on ARK-4 with TempAR). Only for the US v2.00 build: other versions use different code addresses.

![Chase cam](screens/chase_low.png)

## Install

The cheat is [`UCUS98632.ini`](UCUS98632.ini), in CWCheat format.

**PPSSPP:** copy it to `memstick/PSP/Cheats/UCUS98632.ini`, enable cheats (Settings → System → Enable cheats), and start a race.

**Real PSP (ARK-4 + TempAR):** copy it to `SEPLUGINS/TempAR/cheats/UCUS-98632.db`, make sure `PLUGINS.TXT` has `game, TempAR/tempar.prx, on`, and start a race.
CWCheat 0.2.3 doesn't work on ARK-4 with this ISO: it can't read the game ID and makes up a new one each boot.

## Tuning

The settings are at the top of [`tools/patch.py`](tools/patch.py) (height, distance, pitch, FOV range, swing strength). After changing them:

```
python tools/patch.py cwcheat > UCUS98632.ini
```

then copy the file again and restart the game.

## How it works

See [`HACK_NOTES.md`](HACK_NOTES.md) for the camera pipeline, every address used, and what went wrong along the way. In short, the cheat hooks four places in the game's camera code and runs its own code from two debug-print methods the retail game never calls.

The `tools/` folder has the scripts used to find all this through PPSSPP's remote debugger (memory read/write, disassembly, breakpoints).

The game itself is not included. You need your own dump of the game.
