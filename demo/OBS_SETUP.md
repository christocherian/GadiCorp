# OBS Virtual Camera & Vision Simulation Display Setup (HANDOVER)

> Why OBS matters: Infineon Live Lab streams your browser webcam onto **Display 2 (Vision Simulation Display)** inside the lab, which is filmed by the real **HBVCAM OV7675** camera on the PSOC™ Edge E84 EVK. If your webcam uses auto-exposure or auto white-balance, walking out of the frame shifts the whole desk brightness and causes false desk-diff alerts. **OBS locks exposure/WB once** and gives you a 1-click switch to the recorded backup clip if lighting fails.

---

## 1. Import the Scene Collection (2 minutes)

1. Open **OBS Studio** on Windows 11.
2. Menu: **Scene Collection → Import → Add** → select:
   `C:\Users\chris\Desktop\hackathon\demo\obs\handover_obs_scene.json`
3. Menu: **Scene Collection → `HANDOVER_E84_Demo`**.
4. In **Settings → Video**, verify:
   - Base (Canvas) Resolution: `1280x720`
   - Output (Scaled) Resolution: `1280x720`
   - Common FPS Values: `30` (or `24`)

---

## 2. Select Webcam & Lock Exposure / White Balance (CRITICAL!)

1. Double-click **`Webcam — Staged Desk (LOCK EXPOSURE & WB)`** in Sources.
2. Select your physical USB/laptop webcam under **Device**.
3. Click **Configure Video**:
   - **Camera Control tab:**
     - **Exposure:** **UNCHECK Auto**, set manual exposure so the empty desk is evenly lit (not blown out).
     - **Focus:** **UNCHECK Auto**, focus cleanly on the desk tabletop.
     - **Low Light Compensation:** **UNCHECK**.
   - **Video Proc Amp tab:**
     - **White Balance:** **UNCHECK Auto**, lock to match the room lighting (~4500–5500 K).
     - **Backlight Comp:** **0 / OFF**.
4. Click **Apply → OK**.

---

## 3. Frame the 3 Desk Zones & Tape the Umbrella Mark

1. Switch to scene **`2 - Calibration (3-Zone Guide)`** (shows `demo/obs/desk_zones_overlay.png`).
2. Position the camera slightly elevated (30–45° looking down at the desk) so:
   - The **desk surface fills the lower 60%** of the frame.
   - The **left third (Window Zone)** has a clean, uniform surface (light wood or white/grey matte paper works best).
   - No blinking monitor screens or bright direct window glare sit inside the 3 desk boxes.
3. Put a small piece of painter's tape at the **Window Zone crosshair** — that is where the teammate places the **bright high-contrast umbrella** (red, orange, yellow, or bright blue on a light desk).
4. Switch back to **`1 - Live Desk (Locked Cam)`** (overlay hidden!).

---

## 4. Connect to Infineon Live Lab & Capture Clean Baseline

1. In OBS Controls (bottom right), click **Start Virtual Camera**.
2. Open the Infineon Live Lab browser page → **Vision Simulation Display** → select **`OBS Virtual Camera`** as the browser camera source.
3. Verify on **Live Lab Cam 1** that your clean empty desk fills Display 2 without browser scrollbars or glare.
4. Confirm with your own eyes that the desk is completely empty, then in the HANDOVER PWA **Judge / Board drawer** click **`Baseline erfassen (confirmed_clean)`** (`capture_baseline`).
   - Reminder (`CONTRACTS.md` §4b): `capture_baseline` is the **only** way the board stores a desk reference — it never auto-rebaselines.

---

## 5. Recording the Real Backup Clip (Before Sunday 10:00 CET)

`demo/staged_desk_backup.mp4` ships as a **clearly labelled synthetic test reel** so Slot 1 can be tested immediately. During rehearsal:
1. Stay on scene **`1 - Live Desk (Locked Cam)`**.
2. Click **Start Recording** in OBS and act through the 26-second loop cleanly:
   - `0–6 s`: Empty desk (clean baseline).
   - `6–12 s`: Teammate enters, sits, puts bright umbrella on the Window mark.
   - `12–20 s`: Teammate exits frame, leaving ONLY the umbrella on the Window mark.
   - `20–26 s`: Teammate returns, removes umbrella, exits frame → clean empty desk.
3. Save/remux as `demo/staged_desk_backup.mp4` (or point scene `3 - Recorded Desk Backup (MP4)` to your new file).
4. **Honesty Rule (`PLAN.md` §9):** Whenever scene **`3 - Recorded Desk Backup (MP4)`** is active, set `scene = "recorded_scene"` via the Demo Director so the door card and PWA footer accurately show **`REC SCENE+U55`** instead of `LIVE CAM+U55`.
