# Slot-1 audio-path test files (PUBLIC test key only, never a real room key)

Made with the Sound Key tools on Sat 28 Nov ~01:07 CET; both self-check `10/10 GO` with `soundkey/py/labtest.py score`.

| file | what | expected payloads |
|---|---|---|
| `labtest_10x.wav` | 10 different chimes (room Z.2.11b, bookings 1..10, fixed epoch 1764320400), 1.5 s apart, 39.9 s, 16 kHz, peak −12 dBFS | 0x1919c13b 0x2ed14209 0x375f1048 0x45208368 0x5ca04613 0x6ae7c22a 0x7d44e968 0x891a0ece 0x969fe444 0xa2407eb8 |
| `chime_TESTKEY_booking7.wav` | one chime (2 copies + 0.2 s gap = 2.44 s), booking 7, same epoch | 0x7d44e968 (= #7 above) |

These prove the **acoustic path** (browser → lab speaker → PDM mic → decoder). The codes are from a fixed past epoch, so on the board they verify as `expired`/`invalid`, never `ok`: a real check-in needs a fresh chime from the backend (`GET /api/soundkey/Z.2.11b/chime.wav`) or `make_chime.py` without `--epoch` (Slot 2 S2.3).

Regenerate: `python soundkey/py/labtest.py make --out hardware_checks/slot1_audio/labtest_10x.wav` and, with `SOUNDKEY_ROOM_KEY_HEX` set to `codec.TEST_KEY_HEX`, `python soundkey/py/make_chime.py --room Z.2.11b --booking 7 --epoch 1764320400 --out hardware_checks/slot1_audio/chime_TESTKEY_booking7.wav`.
