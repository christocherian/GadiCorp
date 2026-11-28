/* velxio_page_helpers.js - demo inputs for the HANDOVER XIAO sketch in the Velxio editor tab.
 *
 * WHY (found in the live Velxio run, Sat 28 Nov 2026, 10:57-11:20):
 *  1. Camera: Velxio's Camera button needs a webcam ("Webcam error: No camera detected" on a laptop
 *     without one). This helper offers Velxio a stand-in camera: a 640x480 canvas that shows one of
 *     the synthetic demo scenes (esp32_velxio/demo_images/empty.png, person.png, umbrella.png).
 *     The board's real camera driver and the vision heuristic still process every frame.
 *  2. Microphone: Velxio's PDM pump asks for samples at 64 kHz (guestMicHz=64000) but calls its
 *     16 kHz browser ring buffer without the rate, so a real mic arrives 4x too fast with ~75 %
 *     gaps, and the board decodes nothing. feedChime() bypasses the browser mic and writes a chime
 *     WAV straight into the pump at one 16 kHz sample per pump call (the rate the guest decodes).
 *     Result in the live run (Sat 28 Nov, 11:27, fresh page + this helper): 8 feeds of one fresh
 *     chime -> 7 board results: 1 key_ok (source camera_live_optical, then claimed -> RETURN_NOTICE)
 *     and 5 key_bad replay, all decoded and HMAC-checked ON THE BOARD, then 1 key_bad cooldown (the
 *     board's rate limit, answered without a check); 1 feed gave no result. (Earlier hand-made shims
 *     on a page with competing audio hacks gave mostly CRC errors; use a fresh page.) The labelled
 *     director inject_key stays the fallback for beat 1.
 *
 * HONESTY: everything this helper feeds is synthetic demo input. Say so ("demo scenes fed into the
 * simulated camera", "the chime file fed into the simulated microphone"). It never touches the
 * backend, the bridge or the board firmware. After every board boot, press the director button
 * "Szene: Aufnahme / Scene: recorded" in the web app, so its badge says REC SCENE, not LIVE CAM.
 *
 * USE (in this order):
 *   1. Open the Velxio editor and import handover_xiao_velxio.zip (Velxio forgets it on every reload).
 *   2. Paste this whole file into the DevTools console (F12 -> Console) of that tab. If Chrome warns
 *      about pasting, type  allow pasting  and press Enter, then paste again. It prints
 *      "HANDOVER helpers loaded" (a second paste prints "already loaded"). After a page reload:
 *      import and paste again.
 *   3. In the panel (bottom-left), pick empty.png + person.png + umbrella.png together.
 *   4. Press Run, then turn the board's Camera and Mic buttons on (Velxio turns them on by itself
 *      if they were on last time). Velxio's mic request gets silence: no permission prompt.
 *   5. [Empty] [Person] [Umbrella] switch the scene. Never touch Velxio's Camera button mid-demo.
 *   6. Sound Key, easiest: click [Open the HANDOVER app (linked)]. In that app tab, "I'm here" (and the
 *      drawer's replay / expired chimes) play the chime AND hand the same WAV to this tab, which feeds
 *      it into the board's mic at once (digital link, no air path: say so).
 *      By hand instead: fetch a fresh chime in PowerShell, pick it in [chime WAV], click [Feed chime]
 *      at once (a chime is valid about 30-60 s):
 *        $t = (Invoke-RestMethod http://127.0.0.1:8000/api/demo/tokens).tokens.owner; Invoke-WebRequest http://127.0.0.1:8000/api/soundkey/Z.2.11b/chime.wav -Headers @{Authorization="Bearer $t"} -OutFile "$env:TEMP\chime.wav"
 */
(() => {
  if (window.__hoHelpers) return "HANDOVER helpers already loaded";
  const H = (window.__hoHelpers = { imgs: {}, scene: "empty", stream: null, chime: null, pos: -1 });

  // ---------------------------------------------------------------- camera stand-in
  const canvas = document.createElement("canvas");
  canvas.width = 640;  // 4:3, like the sketch's QVGA/QQVGA modes
  canvas.height = 480;
  const g = canvas.getContext("2d");
  g.imageSmoothingEnabled = false;
  setInterval(() => {
    const im = H.imgs[H.scene] || H.imgs.empty;
    if (im) g.drawImage(im, 0, 0, canvas.width, canvas.height);
  }, 100);
  H.stream = canvas.captureStream(10);
  // Velxio's Mic button asks for the real microphone. The board's mic is fed by feedChime() instead,
  // so Velxio gets a silent stand-in: no permission prompt, and no room noise reaches the board.
  const ac = new AudioContext({ sampleRate: 48000 });
  const silent = ac.createMediaStreamDestination();
  const zero = ac.createConstantSource();
  zero.offset.value = 0;
  zero.connect(silent);
  zero.start();
  const md = navigator.mediaDevices;
  const origGum = md.getUserMedia.bind(md);
  const origEnum = md.enumerateDevices.bind(md);
  md.getUserMedia = async (c) => {
    if (c && c.video) return new MediaStream(H.stream.getVideoTracks().map((t) => t.clone()));
    if (c && c.audio) { await ac.resume(); return new MediaStream(silent.stream.getAudioTracks().map((t) => t.clone())); }
    return origGum(c);
  };
  md.enumerateDevices = async () => (await origEnum()).concat([{
    deviceId: "handover-demo-scene", groupId: "handover", kind: "videoinput",
    label: "HANDOVER demo scene (synthetic)", toJSON() { return this; },
  }]);
  H.setScene = (s) => { H.scene = s; return `scene=${s}`; };

  // ---------------------------------------------------------------- PDM pump feed
  function velxioMicPump() {
    // The simulator object is reachable from React state; its bridge.inner.remoteSoc owns the pump.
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
        const soc = sim && sim.bridge && sim.bridge.inner && sim.bridge.inner.remoteSoc;
        if (soc) return soc;
      }
      if (f.child) stack.push(f.child);
      if (f.sibling) stack.push(f.sibling);
    }
    return null;
  }
  H.feedChime = () => {
    const soc = velxioMicPump();
    const mp = soc && soc.micPump;
    if (!mp) return "no mic pump: press Run and switch the board's Mic button ON first";
    if (!H.chime) return "pick a chime WAV first";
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
    return `feeding ${H.chime.duration.toFixed(2)} s into the PDM pump (${mp.rateHz} Hz calls)`;
  };

  // ---------------------------------------------------------------- panel
  const panel = document.createElement("div");
  panel.setAttribute("role", "region");
  panel.setAttribute("aria-label", "HANDOVER demo inputs (synthetic)");
  panel.style.cssText = "position:fixed;left:8px;bottom:8px;z-index:99999;background:#111;color:#eee;" +
    "font:12px system-ui;padding:8px;border:1px solid #555;border-radius:6px;display:grid;gap:6px;max-width:300px";
  const title = document.createElement("strong");
  title.textContent = "HANDOVER demo inputs (synthetic scenes)";
  const scenes = document.createElement("input");
  // Some browser/file-picker combinations do not allow multi-select here. Keep the
  // input single-file and retain every image selected across repeated opens.
  scenes.type = "file"; scenes.multiple = false; scenes.accept = "image/png";
  scenes.setAttribute("aria-label", "choose one demo scene image at a time (empty, person, umbrella)");
  scenes.onchange = async () => {
    const f = scenes.files && scenes.files[0];
    if (!f) return;
    const im = new Image();
    im.src = URL.createObjectURL(f);
    await im.decode();
    H.imgs[f.name.replace(/\.png$/i, "")] = im;
    const loaded = Object.keys(H.imgs);
    const missing = ["empty", "person", "umbrella"].filter((s) => !H.imgs[s]);
    status.textContent = missing.length
      ? `loaded: ${loaded.join(", ")}; choose next: ${missing[0]}.`
      : `scenes ready: ${loaded.join(", ")} - now click Run, Camera and Mic`;
    scenes.value = "";
  };
  const row = document.createElement("div");
  for (const s of ["empty", "person", "umbrella"]) {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = s[0].toUpperCase() + s.slice(1);
    b.style.cssText = "margin-right:4px";
    b.onclick = () => { status.textContent = H.setScene(s); };
    row.appendChild(b);
  }
  const wav = document.createElement("input");
  wav.type = "file"; wav.accept = "audio/wav";
  wav.setAttribute("aria-label", "chime WAV");
  wav.onchange = async () => {
    H.chime = await ac.decodeAudioData(await wav.files[0].arrayBuffer());
    status.textContent = `chime loaded (${H.chime.duration.toFixed(2)} s) - valid about 30-60 s: feed it now`;
  };
  // Linked web app: its "I'm here" chime (and the drawer's replay / expired chimes) arrive here and go
  // straight into the board's mic, so one tap on the phone view is heard by the simulated door.
  H.appUrl = "http://127.0.0.1:8000/";
  const link = document.createElement("button");
  link.type = "button"; link.textContent = "Open the HANDOVER app (linked)";
  link.onclick = () => {
    H.app = window.open(`${H.appUrl}?view=booker&velxio=1`, "handover-app");
    status.textContent = H.app ? "app opened: its chimes now go into the board mic" : "pop-up blocked: allow pop-ups for velxio.dev";
  };
  const feed = document.createElement("button");
  feed.type = "button"; feed.textContent = "Feed chime into the board mic (digital)";
  feed.onclick = () => { status.textContent = H.feedChime(); };
  const status = document.createElement("span");
  status.setAttribute("aria-live", "polite");
  status.textContent = "choose empty.png, person.png and umbrella.png one at a time";
  panel.append(title, scenes, row, link, wav, feed, status);
  document.body.appendChild(panel);
  window.addEventListener("message", async (e) => {
    if (e.origin !== new URL(H.appUrl).origin || !e.data || e.data.type !== "handover-chime") return;
    try {
      H.chime = await ac.decodeAudioData(e.data.wav.slice(0));
      status.textContent = `chime from the app: ${H.feedChime()}`;
    } catch { status.textContent = "a chime from the app could not be decoded"; }
  });
  return "HANDOVER helpers loaded";
})();
