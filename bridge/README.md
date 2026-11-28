# bridge/ - HANDOVER lab-PC bridge (owner: Claude)

**`serial_bridge.py` 1.2.0, for CONTRACTS v1.2** (§1, §4a, §6 incl. the v1.0.2 bridge rules; §12 wins on conflict).
It is one Python file that connects the board to the backend:

```
board: PSOC Edge E84, COM4 UART 115200 8N1 (Live Lab)  ─┐
   or: sim/ / firmware/host/serve.py over TCP           ─┼─ serial_bridge.py ── backend wss://<host>/ws/bridge (Authorization: Bearer)
   or: Velxio ESP32-S3 via MQTT <prefix>/up + /down     ─┘   (lab PC / laptop)    or ws://127.0.0.1:8000/ws/bridge (--local)
```

Check `python serial_bridge.py --version` → `serial_bridge.py 1.2.0 (CONTRACTS v1.2)`. The same version is written as the first line of every log, and the bridge sends it upstream in `{"bridge":"connected","link":...,"bridge_version":"1.2.0"}`.

### What changed in 1.2.1 (security review, Sat 28 Nov)
- `BRIDGE_TOKEN` is sent as `Authorization: Bearer` on the WebSocket handshake, never in the URL (uvicorn's access log printed `?token=`). A token typed into `--backend ...?token=` is moved to the header too. `--token-in-url` keeps the old form for an old backend.
- `--mqtt` to a non-loopback/non-private broker is **refused** unless `--allow-public-broker` is given, and then a random 16-hex `--topic-prefix` is required (see C).

### What changed in 1.2
- **Binding kept across a link reconnect** for the same board startup. If the link drops while the bridge waits for the bind, the binding state (nonce) is kept. After the reconnect, an unbound heartbeat whose `seq` is still increasing means the same startup, so **no second `bind_session`** is sent. A lower `seq` or an `evt boot` means a new startup, and that gets a new bind. If the startup's single bind never reached the link (the write failed), it is written once when the link is back. That is still its first and only bind.
- **Board frames over 768 bytes (incl. `\n`) are dropped and logged** (`ERR` + the raw line as `RX?`). They are never forwarded and never used for binding.
- **COM4-busy guidance:** the bridge never closes other programs. On the first failure it says which programs to close, and it checks (read only, `tasklist`) whether Tera Term (`ttermpro.exe`) is running. It retries every 3 s.
- **`--probe URL`**: one HTTPS GET + one WSS connect to the backend, with round-trip times. Optionally it listens on the board link, read only.
- **`--mqtt HOST[:PORT] --topic-prefix P`**: the Velxio ESP32-S3 second target, with the same binding and relay rules as serial/TCP (paho-mqtt 2.1.0, pinned).
- Version strings: 1.2.0 / CONTRACTS v1.2.

## Relay rules (all link types)
- **Board → backend:** every board line that starts with `{`, parses as a JSON object and is ≤ 768 bytes incl. `\n` goes up as `{"dir":"up","rx_ts":<ms>,"frame":<the board's exact JSON text>}`. Lines starting with `#` (diagnostics) and anything else are **only logged**.
- **Backend → board:** `{"dir":"down","frame":{...}}` is written as `frame` + `\n`, with the same keys, values and key order. It is written only while the link is up and the session is bound. A `bind_session` from the backend, any `kind` other than `cmd`, and anything over 768 bytes are never written.
- **Session binding (§4a). The bridge owns it.** On `evt boot` / `"boot":"unbound"` the bridge:
  1. drops the downlink queue;
  2. reports `{"dir":"up","bridge":"board_unbound","boot":"unbound"}`;
  3. sends `{"v":1,"kind":"cmd","action":"bind_session","boot":"unbound","nonce":<secrets.token_hex(16)>,"id":1}` **once per startup**;
  4. reports `{"dir":"up","bridge":"bound","boot":<nonce>}` when a board frame carries that nonce.

  The binding is never persisted, never replayed and never relayed from the backend.
- **Adopt on (re)connect:** if the first frame after a (re)connect carries a real boot, the bridge adopts it (`"adopted":true`) and does not rebind.
- **Link status:** `connected` (+`link`, `bridge_version`) when the link opens, and `serial_lost` (+`boot`, `link`) when it drops. That includes the TCP and MQTT links, because the backend knows only these 4 statuses. A snapshot is sent on every backend (re)connect.

## Files
| File | What |
|---|---|
| `serial_bridge.py` | the bridge (the only file the lab PC really needs) |
| `requirements.txt` | `pyserial==3.5`, `websockets==17.4`, `paho-mqtt==2.1.0` (paho only for `--mqtt`) (Python ≥ 3.11) |
| `requirements-oldpython.txt` | `websockets==13.1` for Python 3.8–3.10 (the full suite passes with it) |
| `requirements-dev.txt` | + `pytest==9.2.0` (laptop only) |
| `.env.example` | template for `bridge\.env`: `BRIDGE_TOKEN`, optional `BRIDGE_BACKEND`, `MQTT_USERNAME`/`MQTT_PASSWORD` |
| `tests\` | pytest: fake board (TCP), fake backend (WebSocket), **fake MQTT 3.1.1 broker** (`fake_mqtt.py`, pure asyncio) |

---
## A. Laptop / dev (PowerShell, from `C:\Users\chris\Desktop\hackathon`)
```powershell
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install -r bridge\requirements-dev.txt
.\.venv\Scripts\python -m pytest bridge\tests -q                                      # the tests

.\.venv\Scripts\python bridge\serial_bridge.py --tcp 127.0.0.1:7001 --local           # sim + local backend
.\.venv\Scripts\python bridge\serial_bridge.py --tcp 127.0.0.1:7001 --no-backend      # bind + log only
```
Stop with **Ctrl+C**.

---
## B. Infineon Live Lab (Sat 10:00 slot): close Tera Term → `--probe` → `--serial COM4`
**0. Close Tera Term first.** Only one program may own COM4. Close Tera Term (File > Exit), the ModusToolbox / VS Code serial monitor and PuTTY. The bridge never closes other programs. If COM4 is busy it prints `COM4 is busy (access denied). Close Tera Term / any app using COM4, then retry.`, says whether `ttermpro.exe` is running, and retries every 3 s by itself.
```powershell
Get-Process ttermpro -ErrorAction SilentlyContinue      # any output = Tera Term is still running: close it
```

**1. Get the folder onto the lab PC.** On the laptop:
```powershell
Compress-Archive -Force -Path bridge\serial_bridge.py, bridge\requirements.txt, bridge\requirements-oldpython.txt, bridge\README.md, bridge\.env.example -DestinationPath $HOME\Desktop\bridge_deploy.zip
```
Upload it through the Live Lab remote session. If file upload is impossible, `serial_bridge.py` is self-contained: paste it into Notepad on the lab PC and save it as `serial_bridge.py`.
```powershell
New-Item -ItemType Directory -Force $HOME\Desktop\bridge | Out-Null
Expand-Archive -Force $HOME\Downloads\bridge_deploy.zip $HOME\Desktop\bridge     # adjust to where the upload landed
Set-Location $HOME\Desktop\bridge
```

**2. Python + deps.** `py -3` works if `python` is not on PATH.
```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt               # Python >= 3.11
# .\.venv\Scripts\python -m pip install -r requirements-oldpython.txt   # Python 3.8 - 3.10
```
*No internet?* `--serial` and `--probe` do not need paho-mqtt. For an offline install, download the wheels on the laptop for the lab PC's Python (example 3.12) and install from that folder:
```powershell
.\.venv\Scripts\python -m pip download -r bridge\requirements.txt -d bridge\wheels --only-binary=:all: --platform win_amd64 --python-version 3.12   # laptop
.\.venv\Scripts\python -m pip install --no-index --find-links wheels -r requirements.txt                                                       # lab PC
```

**3. Find the port** (COM4 is expected): `.\.venv\Scripts\python -m serial.tools.list_ports -v` → look for `KitProg3 USB-UART (COM4)`.

**4. Token** (remote backend only, Christo types it; it is never committed): `Copy-Item .env.example .env ; notepad .env` or `$env:BRIDGE_TOKEN = "<paste>"`.

**5. `--probe`: does this PC have internet, and how fast is the path to our backend?**
```powershell
.\.venv\Scripts\python serial_bridge.py --probe https://<backend-host>/api/health --backend wss://<backend-host>/ws/bridge
# + also listen on COM4 for 3 s (read only, no bind) to see the heartbeats:
.\.venv\Scripts\python serial_bridge.py --probe https://<backend-host>/api/health --backend wss://<backend-host>/ws/bridge --serial COM4
```
It makes **one HTTPS GET** and prints the times for DNS, TCP+TLS connect, request → first byte and the total. Then it makes **one WSS connect** and prints the handshake time plus 3 ping round trips. With `--serial COM4` it also listens on the port for 3 s (`--probe-listen-s`), and it never writes or binds. Without `--backend`, the WSS URL is derived from the probe URL (`https://host/...` → `wss://host/ws/bridge`). The exit code is 0 only when everything is OK. It also writes `logs\probe-<time>.log`. Example (a real run on the laptop against example.com):
```
[probe 23:54:03] [HTTPS] HTTP 200 OK, 577 bytes | DNS 53 ms -> 172.66.147.243 | TCP+TLS connect 121 ms | request -> first byte 43 ms | total 217 ms
[probe 23:54:03] [HTTPS] internet / this host reachable from this PC: YES
[probe 23:54:03] [WSS] FAILED: handshake rejected: HTTP 404 (no /ws/bridge at this host: ...) after 695 ms; the host IS reachable
```
- `reachable ... YES` → use mode (a) below.
- `NO` → there is no internet, so use mode (b) `--local`.
- WSS `HTTP 403` → the host is reachable, but `BRIDGE_TOKEN` is missing or wrong.

Run the probe **before** starting the bridge. While the probe is connected, the backend counts it as its bridge link for about 1 s, and a running bridge reconnects by itself.

**6. Run the bridge on COM4.** Pick one:
```powershell
.\.venv\Scripts\python serial_bridge.py --serial COM4 --backend wss://<backend-host>/ws/bridge   # (a) internet
.\.venv\Scripts\python serial_bridge.py --serial COM4 --local                                   # (b) backend on the lab PC
.\.venv\Scripts\python serial_bridge.py --serial COM4 --no-backend                              # (c) Slot-1 round trip only
```
In mode (b) the demo runs in the lab PC's browser against `http://127.0.0.1:8000`. Disclose that in the pitch.

**7. Verify.** You should see:
```
[bridge 10:42:10] bridge 1.2.1 (CONTRACTS v1.2) | board: serial COM4 | backend: wss://.../ws/bridge | log: ...
[bridge 10:42:10] board link up: serial COM4 @ 115200 8N1
[bridge 10:42:10] board is UNBOUND (evt boot); ... sending bind_session once (nonce 54b7..a0c2)   <- only right after a RESET
[bridge 10:42:10] board BOUND boot=54b7...a0c2 (bound with our nonce)       <- or "(adopted from the board heartbeat (no rebind))"
  HB  seq=5 rev=0 CHECKING presence=unknown src=camera_live_optical age=180ms boot=54b7..a0c2   <- ~1/s, seq rising
```

**8. Stop and collect the evidence.** Ctrl+C closes COM4 again, so Tera Term can use it. Copy `logs\bridge-*.log` and `logs\probe-*.log` back to the laptop (`bridge\logs\`).

**Wi-Fi TCP alternative** (only if chosen in Slot 1, §1). The board connects to the lab PC as a TCP client: `serial_bridge.py --tcp-listen 0.0.0.0:50007 --local`. One board at a time. Never use it together with COM4.

---
## C. Velxio ESP32-S3 second target (`--mqtt`)
The Seeed XIAO ESP32-S3 Sense runs in the free Velxio browser simulator (allowed by the organisers on Discord, Fri 19:48). Velxio gives the board Wi-Fi with NAT to the internet. localhost/LAN needs a paid gateway, so the board and the bridge meet at an **internet MQTT broker**.

**Public broker = demo data only.** `broker.hivemq.com:1883` (or `test.mosquitto.org`, `broker.emqx.io`) needs no account. Anyone who knows the topic names can read and publish them, so:
- use a **random 16-hex topic prefix** (`python serial_bridge.py --new-topic-prefix` → e.g. `0e21af9550117d7e`), never a name;
- only demo data passes through it: room state, demo session ids like `s-mira`, bind nonces and commands. **No personal data is sent.** The client id is derived from the prefix (`br-<16 hex>`), and the MQTT link carries no token, name or email;
- **a public broker is outside the §12.3 trust model** (trust boundary = the bridge host). The board executes any well-formed cmd from `<prefix>/down`, and the boot nonce + rev are readable on `<prefix>/up`, so whoever can read the topic (some public brokers allow subscribing to `#`) can send any command, including demo-only ones (`reset_scenario`, `set_clock`). The bridge therefore **refuses** a non-private broker unless you pass `--allow-public-broker`, and then requires a random 16-hex prefix. Proposed §12.3 row: *Bridge ↔ Velxio board over MQTT | none on a public broker (topic prefix = obscurity only) | outside the trust model: demo data only; production = a private broker with TLS on both sides + username/password, or per-board MAC'd commands*. Use a private broker with TLS + `MQTT_USERNAME`/`MQTT_PASSWORD` in `.env` (never on the command line) for anything beyond the demo, and stop the bridge after the demo.

**Steps (laptop):**
```powershell
$P = .\.venv\Scripts\python bridge\serial_bridge.py --new-topic-prefix            # once; put the same value in the firmware
# backend on the laptop (see backend\README.md), then:
.\.venv\Scripts\python bridge\serial_bridge.py --probe https://example.com/ --local --mqtt broker.hivemq.com:1883 --allow-public-broker --topic-prefix $P   # broker round trip, read only
.\.venv\Scripts\python bridge\serial_bridge.py --mqtt broker.hivemq.com:1883 --allow-public-broker --topic-prefix $P --local
# optional: TLS on the bridge side (the board side is separate):  --mqtt broker.hivemq.com --mqtt-tls   (port 8883)
```
Then start the simulation in Velxio. You should see `board link up: mqtt://broker.hivemq.com:1883 (sub <P>/up, pub <P>/down)`, then `UNBOUND (evt boot)` → `bind_session once` → `BOUND`, then the `HB` lines. When Velxio restarts the simulation, that is a new startup, and it gets a new bind.

**MQTT topic contract (for the ESP32 firmware, `esp32_velxio/`):**
| | Topic | Direction | Payload | QoS / retain |
|---|---|---|---|---|
| board frames | `<P>/up` | board → bridge | exactly one NDJSON frame (`state`/`ack`/`evt`, or a `#` diagnostic), UTF-8, ≤ 768 bytes incl. `\n`; a trailing `\n` is optional; several `\n`-separated lines in one message are accepted | QoS 0 or 1, **retain = false** (retained messages are ignored as stale) |
| commands | `<P>/down` | bridge → board | one `cmd` JSON + `\n` (the same bytes as the UART) | published QoS 1, never retained; the board may subscribe with QoS 0 or 1 |

Firmware rules:
- **subscribe to `<P>/down` before publishing `evt boot`**, otherwise the single `bind_session` can be missed and the board stays unbound until restarted (§4a: the bridge never resends it);
- `seq` increments on every frame (the bridge uses it to tell "same startup" from "new startup" across broker reconnects);
- use the same `v`, `kind`, `boot` and `seq` fields as the UART protocol (CONTRACTS §3/§4);
- use a client id other than `br-…`/`pr-…`.

**Bridge MQTT behaviour:**
- MQTT 3.1.1, clean session (nothing from an old session is ever replayed).
- No paho auto-reconnect: the bridge's own loop reconnects every `--retry-s`. A broker drop = a link drop: `serial_lost` (`"link":"mqtt"`), then reconnect + resubscribe, with the same binding rules as serial.
- The client id is stable per prefix, so a second bridge on the same prefix takes the connection over instead of binding in parallel. The probe uses `pr-…` and never takes over.

---
## Troubleshooting
| Console says | Do |
|---|---|
| `COM4 is busy (access denied). Close Tera Term / any app using COM4, then retry.` | Close Tera Term / the serial monitor. The bridge retries every 3 s without a restart. The first message says whether `ttermpro.exe` is running. |
| `COM4 not found ...` | Run `python -m serial.tools.list_ports -v`, then `--serial COMx`. |
| `no line from the board for 5 s` | The firmware is not running, or wrong port/baud. With MQTT: the Velxio sim is not running, or the prefix / broker is wrong. |
| `board still unbound N s after bind_session` | The single bind was lost. Press **RESET** (Live Lab) / restart the **Velxio simulation** (a new startup gets a new bind), or restart the bridge. It never auto-resends (§4a). |
| `board link up again while the bind of the previous startup is pending` / `same board startup after the link reconnect` | Expected after a USB/broker blip during binding: no second bind is sent. |
| `dropped a board frame of N bytes incl. newline (max 768 ...)` | The firmware sent an over-long frame. Shorten it (CONTRACTS §1). It was not forwarded. |
| `ignored a retained MQTT message on the up topic` | The firmware published with retain=true. Fix it. Clear the old message by publishing an empty retained message to `<P>/up`. |
| `cannot connect to the MQTT broker ...` | No internet, a wrong host:port, or the broker refused (`refused the connection (Not authorized)` → credentials). It retries. |
| `backend not connected (HTTP 401/403 (check BRIDGE_TOKEN))` | Wrong or missing token. |
| `backend not connected (...)` (other) | The backend is down or there is no internet. It retries with a 1–30 s backoff and buffers the last 2000 messages. Use `--local` without internet. Use `--no-proxy` if a proxy breaks wss. |
| `downlink command NOT sent to board: ...` | Expected while the board is unbound, rebinding or disconnected. The backend's ack timeout / same-id retry (§6) handles it. |

## Behaviour details
- **When a new binding cycle starts** (a fresh nonce, the bind sent once): on every `evt boot`; on an unbound frame while not binding; or on an unbound frame whose `seq` is **lower** than the last unbound `seq` of the startup being bound (a restart whose `evt boot` was lost). An equal or higher `seq` = the same startup → never a second bind.
- **Downlink gating:** written only while the link is up and bound. Dropped (logged) while the link is down, unbound or binding. Held in the first moment after a (re)connect, then flushed (same boot) or dropped (unbound / different boot).
- **Uplink ordering:** a status caused by a board frame (`board_unbound`, `bound`) is sent before that frame. On a backend reconnect, the buffered messages go first, then the snapshot.
- **Over-long lines:** 769 B – 8 KB = dropped, with the text kept in the log. Over 8 KB = discarded (the text is not kept).
- **Secrets:** the token and the MQTT password are masked as `***` in the console and the logs.

## Log format
`<ISO local time with ms> <TAG> <text>`. Tags:

| Tag | Meaning |
|---|---|
| `RX` | board frame, verbatim |
| `RX#` | board diagnostic |
| `RX?` | other, invalid, dropped (> 768 B) or ignored (retained) line |
| `TX` | line written to the board |
| `WS<` | message from the backend |
| `UP` | bridge status sent up |
| `BR` | bridge event |
| `PR` | probe result |
| `ERR` | warning or error |

## Tests
```powershell
.\.venv\Scripts\python -m pytest bridge\tests -q
```
- **`test_bridge.py` (21, v1.0):**
  - binding once;
  - a new startup gets a new nonce;
  - T16 (queued commands dropped);
  - adopt;
  - pass-through in both directions;
  - diagnostics;
  - WS reconnect/buffer/snapshot/token masking;
  - 401;
  - the serial path via a pyserial `socket://` URL;
  - COM4 busy / not found;
  - `--tcp-listen`;
  - units;
  - the CLI subprocess.
- **`test_v12.py` (16):**
  - the binding is kept across a link reconnect for the same startup (no second bind, `bound` not `adopted`);
  - a new startup while the link was down (a lower seq / `evt boot`) gets a new bind;
  - a seq that goes back without `evt boot` rebinds, an equal seq does not;
  - a never-written bind is written once after the reconnect;
  - adopt after a reconnect;
  - 768 B is forwarded, 769 B / 900 B are dropped and logged, and an over-long `evt boot` does not bind;
  - version strings (`--version`, `connected`, the log header);
  - the COM4-busy guidance appears once with Tera Term detection;
  - the read-only `tasklist` check;
  - `--probe`: HTTP+WSS OK (sends nothing to the backend, token masked); failures exit 1; WSS 403 = reachable; derived WSS URL; listening on the board link without writing or binding; CLI subprocess.
- **`test_mqtt.py` (12)**, against `fake_mqtt.py` (an in-process MQTT 3.1.1 broker: QoS 0/1, retain, wildcards, client-id takeover):
  - bind once + relay both ways (QoS 1, not retained, the same bytes as the UART, multi-line messages, `#` diagnostics);
  - binding kept across a broker reconnect, then adopt after a second blip;
  - a new startup after a reconnect gets a new bind;
  - downlink gating (T16, `bind_session` never relayed, > 768 B);
  - retained / > 768 B / > 8 KB ignored;
  - broker refusal (rc 5) and an unreachable broker are reported and retried;
  - a **real paho client as the board** (like the ESP32);
  - the CLI subprocess;
  - `--probe` with `--mqtt` (the broker round trip, never publishes);
  - config validation + the public-broker notice;
  - units;
  - the MQTT password masked in the logs.

**Results I actually ran (Fri 27 Nov ~23:45–23:55, Windows 11, Python 3.12.10):**
- `49 passed` in 28.8 s, 28.8 s and 28.4 s (three runs in a row; websockets 17.4, pyserial 3.5, paho-mqtt 2.1.0, pytest 9.2.0). The original 21 tests are all still green.
- `49 passed in 28.08s` with **websockets 13.1** (the `requirements-oldpython.txt` set) in a scratch venv.
- **Live `--probe https://example.com/`** from this laptop: HTTPS 200 in 217 ms (DNS 53, TCP+TLS 121, first byte 43). The WSS TLS handshake reached the host and got HTTP 404, which was correctly reported as "reachable, no /ws/bridge". Exit 1, as designed.
- **Full stack** `sim/run_e2e.py` (real sim + this bridge + the real backend):
  - **5/17 as checked in.** The script still has v1.0 expectations that the v1.1/v1.2 backend and sim no longer match. It is not my folder and I did not edit it. The bridge steps that ran (S03 bind once + probe id 2) passed.
  - A scratch copy with only those 3 expectations updated gave **17/17 PASS, 98 checks**, incl.:
    - S14: a reset mid-loan → failed:board_reset → a new nonce, one bind per startup;
    - S15: a bridge-only restart → adopt, 0 bind lines.
  - The 3 updated expectations: hero booking `id:7`, `reset:true` before the OWNER_READY re-sync, cmd id ≥ 3.
- **Not tested here:** a real COM4/KitProg3 (Slot 1), and a real public broker with the real Velxio firmware. The ESP32 firmware was not in the repo when this was written.

## Contract questions (the most conservative choice is implemented)
1. **`query_state` on adopt needs an id, so the bridge never sends one.** The backend sends it on `bound` (it already does).
2. **The id high-water mark after a backend restart:** the backend persists it (done in the backend: `id_origin stored`).
3. **Lost bind = stuck unbound** (§4a "once").
   - The ESP32 firmware must subscribe to `<P>/down` before `evt boot`, and the PSOC must emit `evt boot` only after RX is ready.
   - A retry with a fresh nonce after N s would be safe, but it is not allowed by the current contract.
4. **MQTT on a public broker is outside the §12.3 trust model** (anyone who can read the topic can inject commands). 1.2.1 refuses it without `--allow-public-broker` (+ a random prefix); CONTRACTS §12.3 still needs the row proposed in section C.
5. `serial_lost` / `connected` are also used for the TCP and MQTT links (with `"link"`), because the backend accepts only 4 statuses.
6. Done in 1.2.1: the token moved from the query string (§6) to `Authorization: Bearer` (the backend accepts both). CONTRACTS §6 still shows `?token=`.
