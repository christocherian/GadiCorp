/* velxio_webcam_helpers.js - LIVE WEBCAM version of the Velxio demo helper (Sun 29 Nov 2026).
 * A separate file: velxio_page_helpers.js (prepared pictures only) stays as it is.
 *
 * What it does in the Velxio editor tab:
 *  - Camera: the laptop's built-in webcam becomes the board's camera, centre-cropped to 4:3
 *    (640x480), because the sketch expects 4:3 frames and most laptop webcams are 16:9.
 *    One click switches to the prepared pictures (Empty / Person / Umbrella) as a backup, and back.
 *  - Mic: Velxio's microphone request gets silence (its own mic path is broken: the PDM pump reads
 *    its 16 kHz buffer at 64 kHz). The Sound Key chime is fed straight into the board's PDM input.
 *  - Linked app: "Open the HANDOVER app (linked)" opens the web app with ?velxio=1, so "I'm here"
 *    in the app is one tap that the simulated board decodes and checks.
 *
 * HONESTY: with the webcam on, the camera input is live (the web badge LIVE CAM HEURISTIC is then
 * true: do NOT press "Scene: recorded"). If you switch to the prepared pictures, press "Scene: recorded"
 * in the app's director panel so the badge says REC SCENE. The board never identifies people or
 * objects: it compares zones with the empty-room reference ("someone in the zone", "a desk changed").
 *
 * SET UP THE WEBCAM VIEW (this decides whether it works):
 *  - The laptop stands still on a table, with steady light (no window behind, no lamp switching).
 *  - The DESKS fill the BOTTOM QUARTER of the picture: left = window desk, middle, right = door desk.
 *    The panel's preview shows the picture with these zones drawn on it.
 *  - The person sits ABOVE that band (a person only inside the desk band is not counted).
 *  - When the camera starts, the room must be EMPTY for the first seconds: that becomes the reference.
 *    If someone was in view, empty the view and HOLD BTN2 on the Velxio canvas for 3 s (recalibrate).
 *
 * USE (in this order):
 *   1. Velxio editor: import handover_xiao_velxio.zip (Velxio forgets it on every reload).
 *   2. F12 -> Console, paste this whole file ("allow pasting" if Chrome asks). It prints
 *      "HANDOVER webcam helper loaded". Chrome asks once for the camera: click Allow.
 *   3. Optional backup: pick empty.png + person.png + umbrella.png in the panel.
 *   4. Compile, Run, then turn the board's Camera and Mic buttons on.
 *   5. Click "Open the HANDOVER app (linked)".
 */
(() => {
  if (window.__hoHelpers) return "a HANDOVER helper is already loaded on this page: reload the page and paste only one helper";
  const H = (window.__hoHelpers = { mode: "webcam", imgs: {}, scene: "empty", chime: null, pos: -1, video: null });

  // ---------------------------------------------------------------- camera: webcam (4:3 crop) or prepared pictures
  const md = navigator.mediaDevices;
  const origGum = md.getUserMedia.bind(md);
  const origEnum = md.enumerateDevices.bind(md);
  const canvas = document.createElement("canvas");
  canvas.width = 640;
  canvas.height = 480;
  const g = canvas.getContext("2d");
  const video = document.createElement("video");
  video.muted = true;
  video.playsInline = true;
  H.video = video;
  let camErr = "";
  async function startWebcam() {
    if (video.srcObject) return true;
    try {
      video.srcObject = await origGum({ video: { width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
      await video.play();
      return true;
    } catch (e) {
      camErr = `${e.name || "error"}: ${e.message || e}`;
      return false;
    }
  }
  function drawFrame() {
    if (H.mode === "webcam" && video.videoWidth) {
      const vw = video.videoWidth, vh = video.videoHeight, want = 4 / 3;
      let sw = vw, sh = vh;
      if (vw / vh > want) sw = Math.round(vh * want); else sh = Math.round(vw / want);
      g.drawImage(video, (vw - sw) / 2, (vh - sh) / 2, sw, sh, 0, 0, canvas.width, canvas.height);
    } else {
      const im = H.imgs[H.scene] || H.imgs.empty;
      if (im) g.drawImage(im, 0, 0, canvas.width, canvas.height);
      else { g.fillStyle = "#000"; g.fillRect(0, 0, canvas.width, canvas.height); }
    }
  }
  setInterval(drawFrame, 100);
  const stream = canvas.captureStream(10);

  // Velxio's mic gets silence; the chime is fed into the PDM pump directly (see feedChime).
  const ac = new AudioContext({ sampleRate: 48000 });
  const silent = ac.createMediaStreamDestination();
  const zero = ac.createConstantSource();
  zero.offset.value = 0;
  zero.connect(silent);
  zero.start();
  md.getUserMedia = async (c) => {
    if (c && c.video) return new MediaStream(stream.getVideoTracks().map((t) => t.clone()));
    if (c && c.audio) { await ac.resume(); return new MediaStream(silent.stream.getAudioTracks().map((t) => t.clone())); }
    return origGum(c);
  };
  md.enumerateDevices = async () => (await origEnum()).concat([{
    deviceId: "handover-camera", groupId: "handover", kind: "videoinput",
    label: "HANDOVER camera (webcam 4:3 or prepared pictures)", toJSON() { return this; },
  }]);

  // ---------------------------------------------------------------- PDM pump feed (same as velxio_page_helpers.js)
  function velxioSimulator() {
    const root = document.getElementById("root");
    const rk = root && Object.keys(root).find((k) => k.startsWith("__reactContainer"));
    const stack = rk ? [root[rk]] : [];
    const seen = new WeakSet();
    const find = (o, d) => {
      if (!o || typeof o !== "object" || d > 5 || seen.has(o)) return null;
      seen.add(o);
      if (typeof o.setMicrophoneSource === "function" && o.bridge) return o;
      for (const k of Object.keys(o).slice(0, 400)) {
        if (k === "stateNode" || k.startsWith("__react")) continue;
        let v; try { v = o[k]; } catch { continue; }
        const r = v && typeof v === "object" ? find(v, d + 1) : null;
        if (r) return r;
      }
      return null;
    };
    while (stack.length) {
      const f = stack.pop();
      for (let h = f.memoizedState, i = 0; h && i < 80; h = h.next, i++) {
        const sim = find(h.memoizedState, 0);
        if (sim && sim.bridge && sim.bridge.inner && sim.bridge.inner.remoteSoc) return sim;
      }
      if (f.child) stack.push(f.child);
      if (f.sibling) stack.push(f.sibling);
    }
    return null;
  }
  // The simulator gateway can close while the firmware is still running. Without
  // reconnecting, MQTT/DNS fails forever and every app keeps its last door colour.
  H.reconnectNetwork = () => {
    const sim = velxioSimulator();
    const net = sim && sim.bridge && sim.bridge.inner && sim.bridge.inner.netBridge;
    if (net && !net.connected && (!net.socket || net.socket.readyState === WebSocket.CLOSED)) net.connect();
    // If this helper was loaded after Camera was enabled, that existing stream
    // still contains the old webcam. Substitute only the chosen prepared input;
    // the native camera driver and the board's vision code still process it.
    const bridge = sim && sim.bridge && (sim.bridge.inner || sim.bridge);
    if (bridge && H.cameraBridge !== bridge) {
      H.cameraBridge = bridge;
      const send = bridge.sendCameraFrame.bind(bridge);
      bridge.sendCameraFrame = (bytes, w, h) => {
        const frame = H.pictureFrames && H.pictureFrames[H.scene];
        if (H.mode === "pictures" && frame) send(frame, 320, 240);
        else send(bytes, w, h);
      };
    }
  };
  setInterval(H.reconnectNetwork, 3000);
  H.feedChime = () => {
    const sim = velxioSimulator();
    const soc = sim && sim.bridge && sim.bridge.inner && sim.bridge.inner.remoteSoc;
    const mp = soc && soc.micPump;
    if (!mp) return "no mic pump: press Run and switch the board's Mic button ON first";
    if (!H.chime) return "no chime yet";
    const data = H.chime.getChannelData(0);
    let peak = 0;
    for (let i = 0; i < data.length; i++) peak = Math.max(peak, Math.abs(data[i]));
    const gain = peak > 0 ? 0.5 / peak : 0;
    const step = H.chime.sampleRate / 16000;  // one 16 kHz sample per pump call
    mp.source = () => {
      if (H.pos < 0) return 0;
      const i = Math.floor(H.pos), f = H.pos - i;
      const a = data[i] || 0, b = data[i + 1] || 0;
      H.pos += step;
      if (H.pos >= data.length - 1) H.pos = -1;
      return ((a + (b - a) * f) * gain * 32767) | 0;
    };
    H.pos = 0;
    return `feeding ${H.chime.duration.toFixed(2)} s into the board mic`;
  };

  // ---------------------------------------------------------------- panel
  const panel = document.createElement("div");
  panel.setAttribute("role", "region");
  panel.setAttribute("aria-label", "HANDOVER demo inputs (webcam)");
  panel.style.cssText = "position:fixed;left:8px;bottom:8px;z-index:99999;background:#111;color:#eee;" +
    "font:12px system-ui;padding:8px;border:1px solid #555;border-radius:6px;display:grid;gap:6px;width:260px";
  const title = document.createElement("strong");
  title.textContent = "HANDOVER camera: LIVE WEBCAM";
  // preview with the three desk zones (bottom quarter) drawn on top
  const prev = document.createElement("canvas");
  prev.width = 240; prev.height = 180;
  prev.setAttribute("aria-label", "camera preview with the desk zones");
  const pg = prev.getContext("2d");
  setInterval(() => {
    pg.drawImage(canvas, 0, 0, prev.width, prev.height);
    const y = prev.height * 0.75, w = prev.width / 3;
    pg.strokeStyle = "#f59e0b"; pg.lineWidth = 2;
    pg.fillStyle = "#f59e0b"; pg.font = "10px system-ui";
    ["window desk", "middle desk", "door desk"].forEach((name, i) => {
      pg.strokeRect(i * w + 1, y, w - 2, prev.height - y - 1);
      pg.fillText(name, i * w + 4, prev.height - 4);
    });
  }, 200);
  const status = document.createElement("span");
  status.setAttribute("aria-live", "polite");
  const camRow = document.createElement("div");
  const btn = (label, fn) => {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = label; b.style.cssText = "margin:0 4px 4px 0";
    b.onclick = fn; camRow.appendChild(b); return b;
  };
  btn("Webcam", async () => {
    H.mode = "webcam";
    status.textContent = (await startWebcam()) ? "LIVE WEBCAM (badge: LIVE CAM)" : `webcam failed (${camErr}): use the pictures`;
    title.textContent = "HANDOVER camera: LIVE WEBCAM";
  });
  for (const s of ["empty", "person", "umbrella"]) {
    btn(`Picture: ${s}`, () => {
      if (!H.imgs[s]) { status.textContent = "pick the 3 PNGs below first"; return; }
      H.mode = "pictures"; H.scene = s;
      title.textContent = "HANDOVER camera: PREPARED PICTURES";
      status.textContent = `picture: ${s} (press "Scene: recorded" in the app)`;
    });
  }
  const scenes = document.createElement("input");
  scenes.type = "file"; scenes.multiple = true; scenes.accept = "image/png";
  scenes.setAttribute("aria-label", "backup pictures (empty, person, umbrella)");
  scenes.onchange = async () => {
    H.pictureFrames ||= {};
    for (const f of scenes.files) {
      const im = new Image();
      im.src = URL.createObjectURL(f);
      await im.decode();
      H.imgs[f.name.replace(/\.png$/i, "")] = im;
      const c = document.createElement("canvas");
      c.width = 320; c.height = 240;
      c.getContext("2d").drawImage(im, 0, 0, 320, 240);
      const jpeg = await new Promise((resolve) => c.toBlob(resolve, "image/jpeg", 0.8));
      H.pictureFrames[f.name.replace(/\.png$/i, "")] = new Uint8Array(await jpeg.arrayBuffer());
    }
    status.textContent = `backup pictures loaded: ${Object.keys(H.imgs).join(", ")}`;
  };
  H.appUrl = "http://127.0.0.1:8000/";
  const link = document.createElement("button");
  link.type = "button"; link.textContent = "Open the HANDOVER app (linked)";
  link.onclick = () => {
    H.app = window.open(`${H.appUrl}?view=booker&velxio=1`, "handover-app");
    status.textContent = H.app ? "app opened: its chimes now go into the board mic" : "pop-up blocked: allow pop-ups for velxio.dev";
  };
  // the presenter screen (web/presenter.html): it opens the students' phones and relays their chime here
  const student = document.createElement("button");
  student.type = "button"; student.textContent = "Open the PRESENTER screen (linked)";
  student.onclick = () => {
    H.app = window.open(`${H.appUrl}presenter.html`, "handover-presenter");
    status.textContent = H.app ? "presenter opened: open the phones from there; their check-in sound goes into the board mic" : "pop-up blocked: allow pop-ups for velxio.dev";
  };
  const wav = document.createElement("input");
  wav.type = "file"; wav.accept = "audio/wav";
  wav.setAttribute("aria-label", "chime WAV (by hand)");
  wav.onchange = async () => {
    H.chime = await ac.decodeAudioData(await wav.files[0].arrayBuffer());
    status.textContent = H.feedChime();
  };
  panel.append(title, prev, camRow, scenes, student, link, wav, status);
  document.body.appendChild(panel);
  window.addEventListener("message", async (e) => {
    if (e.origin !== new URL(H.appUrl).origin || !e.data || e.data.type !== "handover-chime") return;
    try {
      H.chime = await ac.decodeAudioData(e.data.wav.slice(0));
      status.textContent = `chime from the app: ${H.feedChime()}`;
    } catch { status.textContent = "a chime from the app could not be decoded"; }
  });
  startWebcam().then((ok) => {
    status.textContent = ok ? "LIVE WEBCAM on. Keep the room empty while the board camera starts."
      : `webcam failed (${camErr}). Pick the 3 PNGs and use the Picture buttons.`;
    if (!ok) { H.mode = "pictures"; title.textContent = "HANDOVER camera: PREPARED PICTURES"; }
  });
  return "HANDOVER webcam helper loaded";
})();
