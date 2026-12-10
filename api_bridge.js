/**
 * Sahaya Dual-Mode API Bridge
 * - When local Python server (app.py) is running: uses real /api/* endpoints (multi-laptop sync + real Gmail SMTP).
 * - When hosted statically on GitHub Pages or opened directly via file://index.html: seamlessly uses a full
 *   in-browser LocalStorage engine so every page, login, booking, IVR, timer, and Excel upload works out of the box.
 */
(function () {
  const realFetch = window.fetch ? window.fetch.bind(window) : null;
  const STORAGE_KEY = "sahaya_static_state_v11";
  const MIN_GHAT = 101;
  const MAX_GHAT = 625;
  const ADMIN_ID = "Admin123";
  const ADMIN_PWD = "Admin@123";
  const SERVICE_TYPES = ["Wheelchair", "Assistance", "Wheelchair + Bathing"];
  const adminTokens = new Set();

  let backendMode = null; // "python" | "static"
  let probePromise = null;

  async function detectBackend() {
    if (backendMode) return backendMode;
    if (probePromise) return probePromise;

    const proto = window.location.protocol;
    const host = (window.location.hostname || "").toLowerCase();
    if (!realFetch || proto === "file:" || host.endsWith(".github.io") || host.endsWith(".netlify.app") || host.endsWith(".vercel.app")) {
      backendMode = "static";
      return backendMode;
    }

    probePromise = (async () => {
      try {
        const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
        const timer = ctrl ? setTimeout(() => ctrl.abort(), 1200) : null;
        const res = await realFetch("/api/health", {
          cache: "no-store",
          signal: ctrl ? ctrl.signal : undefined,
        });
        if (timer) clearTimeout(timer);
        if (res.ok) {
          const data = await res.json();
          if (data && data.backend === "python") {
            backendMode = "python";
            return backendMode;
          }
        }
      } catch (e) {}
      backendMode = "static";
      return backendMode;
    })();
    return probePromise;
  }

  function nowTs() {
    return Date.now() / 1000;
  }

  function fmtTime(ts) {
    const d = new Date((ts || nowTs()) * 1000);
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: true });
  }

  function ghatCoords(gnum) {
    const off = (gnum - 101) * 0.00012;
    return [Number((16.995 + off).toFixed(6)), Number((81.772 - off * 0.15).toFixed(6))];
  }

  function haversineM(lat1, lng1, lat2, lng2) {
    const r = 6371000;
    const rad = x => (x * Math.PI) / 180;
    const p1 = rad(lat1), p2 = rad(lat2);
    const dp = rad(lat2 - lat1), dl = rad(lng2 - lng1);
    const a = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
    return Math.round(2 * r * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)));
  }

  function validateGhat(val) {
    const num = Number(String(val == null ? "" : val).trim());
    if (!Number.isInteger(num) || num < MIN_GHAT || num > MAX_GHAT) {
      return { num: null, err: `Ghat number must be between ${MIN_GHAT} and ${MAX_GHAT}.` };
    }
    return { num, err: null };
  }

  function defaultState(preserveSmtp) {
    const ts = nowTs();
    const [gLat, gLng] = ghatCoords(101);
    const settings = {
      active_ghat: 101,
      expected_time_sec: 1800,
      accept_timeout_sec: 60,
      helpline_number: "1800-2027-555",
      admin_email: "admin.ghat101@example.com",
      smtp_enabled: false,
      smtp_host: "smtp.gmail.com",
      smtp_port: 587,
      smtp_user: "",
      smtp_password: "",
    };
    if (preserveSmtp) {
      ["admin_email", "smtp_enabled", "smtp_host", "smtp_port", "smtp_user", "smtp_password"].forEach(k => {
        if (k in preserveSmtp) settings[k] = preserveSmtp[k];
      });
    }
    return {
      next_req_num: 1001,
      next_vol_num: 105,
      settings,
      volunteers: [
        {
          id: "VOL-101", name: "Ramesh Naidu", phone: "+91 98480 11201", email: "ramesh.volunteer@example.com",
          ghat_number: 101, status: "available", queue_order: 1, current_request_id: null, completed_count: 2,
          requeued_at_bottom: false, unaccepted_alert_active: false, unaccepted_alert_msg: "", unaccepted_count: 0, logged_in: false,
          location: { lat: Number((gLat + 0.0002).toFixed(6)), lng: Number((gLng + 0.0003).toFixed(6)), accuracy: 12, source: "simulated", landmark: "Ghat 101 — Main Entry", updated_at: ts },
        },
        {
          id: "VOL-102", name: "Lakshmi Devi", phone: "+91 98480 11202", email: "lakshmi.volunteer@example.com",
          ghat_number: 101, status: "available", queue_order: 2, current_request_id: null, completed_count: 1,
          requeued_at_bottom: false, unaccepted_alert_active: false, unaccepted_alert_msg: "", unaccepted_count: 0, logged_in: false,
          location: { lat: Number((gLat - 0.0001).toFixed(6)), lng: Number((gLng - 0.0002).toFixed(6)), accuracy: 14, source: "simulated", landmark: "Ghat 101 — Ramp Gate", updated_at: ts },
        },
        {
          id: "VOL-103", name: "Suresh Babu", phone: "+91 98480 11203", email: "suresh.volunteer@example.com",
          ghat_number: 101, status: "available", queue_order: 3, current_request_id: null, completed_count: 0,
          requeued_at_bottom: false, unaccepted_alert_active: false, unaccepted_alert_msg: "", unaccepted_count: 0, logged_in: false,
          location: { lat: gLat, lng: gLng, accuracy: 20, source: "not_shared", landmark: "Waiting for login GPS", updated_at: ts },
        },
        {
          id: "VOL-104", name: "Padma Kumari", phone: "+91 98480 11204", email: "padma.volunteer@example.com",
          ghat_number: 101, status: "available", queue_order: 4, current_request_id: null, completed_count: 3,
          requeued_at_bottom: false, unaccepted_alert_active: false, unaccepted_alert_msg: "", unaccepted_count: 0, logged_in: false,
          location: { lat: Number((gLat - 0.0002).toFixed(6)), lng: Number((gLng + 0.0001).toFixed(6)), accuracy: 10, source: "simulated", landmark: "Ghat 101 — Bathing Bay", updated_at: ts },
        },
      ],
      requests: [],
      emails: [],
      alerts: [
        { id: "ALT-" + Math.floor(ts), level: "info", message: "Ghat 101 ready with 4 volunteers (IDs VOL-101 to VOL-104, Password: PG101).", time_str: fmtTime(ts), ts },
      ],
    };
  }

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const st = JSON.parse(raw);
        if (st && st.settings && typeof st.settings.active_ghat === "number") return st;
      }
    } catch (e) {}
    const fresh = defaultState();
    saveState(fresh);
    return fresh;
  }

  function saveState(st) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(st));
    } catch (e) {}
  }

  function addAlert(st, level, message) {
    const ts = nowTs();
    st.alerts.unshift({ id: "ALT-" + Math.floor(ts * 1000), level, message, time_str: fmtTime(ts), ts });
    st.alerts = st.alerts.slice(0, 60);
  }

  function logEmail(st, to, role, subject, body, reqId) {
    const ts = nowTs();
    st.emails.unshift({
      id: "EML-" + Math.floor(ts * 1000) + "-" + Math.floor(Math.random() * 90 + 10),
      to: to || "-",
      role,
      subject,
      body,
      req_id: reqId || "",
      time_str: fmtTime(ts),
      ts,
      delivery_status: "Logged in Outbox (Static Web Mode — run python app.py locally for live Gmail SMTP)",
    });
    st.emails = st.emails.slice(0, 80);
  }

  function findVol(st, vid) {
    const t = String(vid || "").trim().toUpperCase();
    return st.volunteers.find(v => v.id.toUpperCase() === t) || null;
  }

  function findReq(st, rid) {
    return st.requests.find(r => r.id === rid) || null;
  }

  function maxQueueOrder(st) {
    return st.volunteers.reduce((m, v) => Math.max(m, v.queue_order || 0), 0);
  }

  function getNextAvailable(st, ghatNum, excludeIds) {
    const ex = new Set(excludeIds || []);
    const cands = st.volunteers.filter(v => Number(v.ghat_number) === Number(ghatNum) && v.status === "available" && !ex.has(v.id));
    if (!cands.length) return null;
    cands.sort((a, b) => a.queue_order - b.queue_order);
    return cands[0];
  }

  function assignTopVol(st, req) {
    const vol = getNextAvailable(st, req.ghat_number, req.tried_volunteer_ids);
    if (!vol) return false;
    const ts = nowTs();
    vol.status = "pending_accept";
    vol.current_request_id = req.id;
    vol.requeued_at_bottom = false;
    req.status = "pending_accept";
    req.assigned_volunteer_id = vol.id;
    req.assigned_volunteer_name = vol.name;
    req.assigned_volunteer_phone = vol.phone;
    req.assigned_at = ts;
    req.assigned_at_str = fmtTime(ts);
    req.unaccepted_alert_sent = false;
    if (!req.tried_volunteer_ids.includes(vol.id)) req.tried_volunteer_ids.push(vol.id);

    addAlert(st, "info", `${req.id} (Ghat ${req.ghat_number}) dispatched to ${vol.name} (${vol.id}).`);
    if (vol.email) {
      logEmail(
        st, vol.email, "Volunteer",
        `[NEW REQUEST] ${req.id} — Ghat ${req.ghat_number} (${req.service_type})`,
        `Namaskaram ${vol.name} (${vol.id}),\n\nA pilgrim request (${req.id}) at Ghat ${req.ghat_number} (${req.service_type}) has been assigned to you.\nPilgrim: ${req.pilgrim_name} (${req.pilgrim_phone})\nPlease log in and click Accept within 1 minute.`,
        req.id
      );
    }
    return true;
  }

  function runWatchdog(st) {
    const ts = nowTs();
    let changed = false;
    const acceptTimeout = Number(st.settings.accept_timeout_sec || 60);
    const expectedTime = Number(st.settings.expected_time_sec || 1800);
    const adminEmail = st.settings.admin_email || "";

    // 1. 1-min unaccepted alert -> Email ONLY to Admin (NOT to volunteer)
    st.requests.forEach(req => {
      if (req.status === "pending_accept" && req.assigned_at && !req.unaccepted_alert_sent) {
        if (ts - req.assigned_at >= acceptTimeout) {
          req.unaccepted_alert_sent = true;
          const oldVol = findVol(st, req.assigned_volunteer_id);
          const timeoutLabel = acceptTimeout === 60 ? "1 minute" : (acceptTimeout < 120 ? `${acceptTimeout}s` : `${(acceptTimeout / 60).toFixed(1)} min`);
          if (oldVol) {
            oldVol.unaccepted_alert_active = true;
            oldVol.unaccepted_count = (oldVol.unaccepted_count || 0) + 1;
            oldVol.unaccepted_alert_msg = `Did not accept ${req.id} (${req.service_type}) at Ghat ${req.ghat_number} within ${timeoutLabel}.`;
            const loc = oldVol.location || {};
            const locStr = `${loc.landmark || "Unknown"} (${loc.lat || "-"}, ${loc.lng || "-"})`;

            const nextVol = getNextAvailable(st, req.ghat_number, req.tried_volunteer_ids);
            let reassignedNote = "No other free volunteer available — request is still awaiting acceptance.";
            if (nextVol) {
              oldVol.status = "available";
              oldVol.current_request_id = null;
              oldVol.queue_order = maxQueueOrder(st) + 1;
              oldVol.requeued_at_bottom = false;
              assignTopVol(st, req);
              reassignedNote = `Request automatically passed to ${nextVol.name} (${nextVol.id}).`;
            }

            addAlert(st, "danger", `NOT ACCEPTING REQUEST: ${oldVol.name} (${oldVol.id}, ${oldVol.phone}) did not accept ${req.id} at Ghat ${req.ghat_number} for ${timeoutLabel}! ${reassignedNote}`);

            logEmail(
              st,
              adminEmail,
              "Admin",
              `[ADMIN ALERT] Volunteer ${oldVol.name} (${oldVol.id}) Did Not Accept Request Within ${timeoutLabel} — Ghat ${req.ghat_number}`,
              `ADMIN ATTENTION REQUIRED — Volunteer Unresponsive on Incoming Request\n\n` +
              `Volunteer ${oldVol.name} (${oldVol.id}) was marked available at Ghat ${req.ghat_number}, received pilgrim request ${req.id}, and has NOT accepted it within ${timeoutLabel}.\n\n` +
              `Volunteer Details:\n  Name           : ${oldVol.name} (${oldVol.id})\n  Phone          : ${oldVol.phone}\n  Last Known GPS : ${locStr}\n\n` +
              `Waiting Pilgrim Details:\n  Request ID     : ${req.id} (${req.service_type})\n  Pilgrim        : ${req.pilgrim_name} (${req.pilgrim_phone})\n  Ghat Number    : Ghat ${req.ghat_number}\n\n` +
              `Current Action   : ${reassignedNote}\n\n` +
              `Please check the Volunteer Block in the Admin Control Room to verify their live location or contact ${oldVol.name} directly at ${oldVol.phone}.`,
              req.id
            );
          }
          changed = true;
        }
      }
    });

    // 2. Overdue completion check after PIN verified
    st.requests.forEach(req => {
      if (req.status === "in_progress" && req.pickup_verified_at && !req.overdue_alert_sent) {
        if (ts - req.pickup_verified_at >= expectedTime) {
          req.status = "overdue";
          req.overdue_alert_sent = true;
          req.overdue_at = ts;
          const vol = findVol(st, req.assigned_volunteer_id);
          if (vol) vol.status = "overdue";
          const expLabel = expectedTime < 120 ? `${expectedTime}s` : `${(expectedTime / 60).toFixed(1)} min`;
          const vName = vol ? vol.name : "Unknown";
          const vPhone = vol ? vol.phone : "-";
          addAlert(st, "danger", `TIME EXCEEDED: ${vName} (${vPhone}) on ${req.id} at Ghat ${req.ghat_number}.`);
          logEmail(st, adminEmail, "Admin", `[TIME EXCEEDED] ${vName} — ${req.id} (Ghat ${req.ghat_number})`,
            `Volunteer ${vName} (${vPhone}) exceeded ${expLabel} on ${req.id} at Ghat ${req.ghat_number}. Open Volunteer Block to check live GPS.`, req.id);
          if (vol && vol.email) {
            logEmail(st, vol.email, "Volunteer", `[TIME EXCEEDED] Update Status for ${req.id}`,
              `Hello ${vName},\n\nExpected time (${expLabel}) exceeded for ${req.id}. Click Work Completed once pilgrim reaches exit safely.`, req.id);
          }
          changed = true;
        }
      }
    });

    if (changed) saveState(st);
  }

  // --- Browser-native pure-JS .xlsx & .csv parser for static/GitHub Pages mode ---
  function colLettersToIdx(ref) {
    const letters = String(ref || "").replace(/[^A-Za-z]/g, "").toUpperCase();
    let idx = 0;
    for (let i = 0; i < letters.length; i++) idx = idx * 26 + (letters.charCodeAt(i) - 64);
    return Math.max(0, idx - 1);
  }

  async function inflateRaw(uint8) {
    if (typeof DecompressionStream === "undefined") {
      throw new Error("Error in Excel file: Your browser cannot extract .xlsx offline. Upload a .csv file or run python app.py.");
    }
    const ds = new DecompressionStream("deflate-raw");
    const writer = ds.writable.getWriter();
    writer.write(uint8);
    writer.close();
    const buf = await new Response(ds.readable).arrayBuffer();
    return new Uint8Array(buf);
  }

  async function unzipEntries(bytes) {
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    // Find End of Central Directory (0x06054b50)
    let eocd = -1;
    for (let i = bytes.length - 22; i >= Math.max(0, bytes.length - 65557); i--) {
      if (view.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
    }
    if (eocd === -1) throw new Error("Error in Excel file: File is corrupted or not a valid .xlsx Excel workbook.");

    const cdCount = view.getUint16(eocd + 10, true);
    let pos = view.getUint32(eocd + 16, true);
    const out = {};
    const dec = new TextDecoder("utf-8");

    for (let i = 0; i < cdCount; i++) {
      if (view.getUint32(pos, true) !== 0x02014b50) break;
      const method = view.getUint16(pos + 10, true);
      const compSize = view.getUint32(pos + 20, true);
      const nameLen = view.getUint16(pos + 28, true);
      const extraLen = view.getUint16(pos + 30, true);
      const commentLen = view.getUint16(pos + 32, true);
      const localOff = view.getUint32(pos + 42, true);
      const name = dec.decode(bytes.subarray(pos + 46, pos + 46 + nameLen));
      pos += 46 + nameLen + extraLen + commentLen;

      if (name.endsWith(".xml") || name.endsWith(".rels")) {
        const lNameLen = view.getUint16(localOff + 26, true);
        const lExtraLen = view.getUint16(localOff + 28, true);
        const dataStart = localOff + 30 + lNameLen + lExtraLen;
        const slice = bytes.subarray(dataStart, dataStart + compSize);
        let raw;
        if (method === 0) raw = slice;
        else if (method === 8) raw = await inflateRaw(slice);
        else continue;
        out[name] = dec.decode(raw);
      }
    }
    return out;
  }

  async function readXlsxRowsJS(bytes) {
    const files = await unzipEntries(bytes);
    const parser = new DOMParser();
    const shared = [];
    if (files["xl/sharedStrings.xml"]) {
      const doc = parser.parseFromString(files["xl/sharedStrings.xml"], "application/xml");
      const sis = doc.getElementsByTagName("si");
      for (let i = 0; i < sis.length; i++) {
        const ts = sis[i].getElementsByTagName("t");
        let s = "";
        for (let j = 0; j < ts.length; j++) s += ts[j].textContent || "";
        shared.push(s);
      }
    }

    let sheetXml = files["xl/worksheets/sheet1.xml"];
    if (!sheetXml) {
      const k = Object.keys(files).sort().find(n => n.startsWith("xl/worksheets/sheet") && n.endsWith(".xml"));
      if (k) sheetXml = files[k];
    }
    if (!sheetXml) throw new Error("Error in Excel file: No worksheet found inside workbook.");

    const wsDoc = parser.parseFromString(sheetXml, "application/xml");
    const rowEls = wsDoc.getElementsByTagName("row");
    const rows = [];
    for (let i = 0; i < rowEls.length; i++) {
      const cEls = rowEls[i].getElementsByTagName("c");
      const map = {};
      let maxC = -1;
      for (let j = 0; j < cEls.length; j++) {
        const c = cEls[j];
        const ref = c.getAttribute("r") || "";
        const idx = ref ? colLettersToIdx(ref) : maxC + 1;
        const t = c.getAttribute("t") || "";
        let val = "";
        if (t === "inlineStr") {
          const ts = c.getElementsByTagName("t");
          for (let k = 0; k < ts.length; k++) val += ts[k].textContent || "";
        } else {
          const vEl = c.getElementsByTagName("v")[0];
          if (vEl && vEl.textContent != null) {
            const raw = vEl.textContent.trim();
            if (t === "s") val = shared[Number(raw)] || raw;
            else val = /^\d+\.0+$/.test(raw) ? raw.split(".")[0] : raw;
          }
        }
        map[idx] = val.trim();
        if (idx > maxC) maxC = idx;
      }
      if (maxC >= 0) {
        const arr = [];
        for (let c = 0; c <= maxC; c++) arr.push(map[c] || "");
        if (arr.some(x => x !== "")) rows.push(arr);
      }
    }
    return rows;
  }

  function readCsvRowsJS(bytes) {
    const text = new TextDecoder("utf-8").decode(bytes).replace(/^\uFEFF/, "");
    return text.split(/\r?\n/).map(line => line.split(",").map(s => s.replace(/^"|"$/g, "").trim())).filter(r => r.some(x => x !== ""));
  }

  async function parseExcelJS(filename, b64, defaultGhat) {
    const fn = String(filename || "").toLowerCase();
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    if (bytes.length < 4) throw new Error("Error in Excel file: Uploaded file is empty.");

    let rows;
    if (fn.endsWith(".xlsx")) rows = await readXlsxRowsJS(bytes);
    else if (fn.endsWith(".csv")) rows = readCsvRowsJS(bytes);
    else throw new Error("Error in Excel file: Unsupported format. Upload a valid .xlsx or .csv file.");

    if (rows.length < 2) throw new Error("Error in Excel file: File must have a header row and at least one volunteer row.");

    const norm = s => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");
    const idSet = new Set(["volunteerid", "volid", "id", "empid", "memberid"]);
    const nameSet = new Set(["name", "volunteername", "fullname", "membername", "volunteer"]);
    const phoneSet = new Set(["phone", "phonenumber", "mobile", "mobilenumber", "contact", "contactnumber", "tel"]);
    const emailSet = new Set(["email", "emailid", "emailaddress", "mail", "gmail"]);
    const ghatSet = new Set(["ghat", "ghatnumber", "ghatno", "ghatnum", "ghatid"]);

    let colMap = null, hIdx = -1;
    for (let r = 0; r < Math.min(5, rows.length); r++) {
      const f = {};
      rows[r].forEach((cell, c) => {
        const nh = norm(cell);
        if (idSet.has(nh) && !("id" in f)) f.id = c;
        else if (nameSet.has(nh) && !("name" in f)) f.name = c;
        else if (phoneSet.has(nh) && !("phone" in f)) f.phone = c;
        else if (emailSet.has(nh) && !("email" in f)) f.email = c;
        else if (ghatSet.has(nh) && !("ghat" in f)) f.ghat = c;
      });
      if ("name" in f && "phone" in f) { colMap = f; hIdx = r; break; }
    }
    if (hIdx === -1) throw new Error("Error in Excel file: Missing required columns ('Name' and 'Phone').");

    const extracted = [];
    for (let r = hIdx + 1; r < rows.length; r++) {
      const row = rows[r];
      const get = k => (colMap[k] != null && colMap[k] < row.length) ? String(row[colMap[k]]).trim() : "";
      const name = get("name"), phone = get("phone"), email = get("email"), id = get("id").toUpperCase(), rawG = get("ghat");
      if (!name && !phone && !email) continue;
      if (!name || !phone) continue;
      let gnum = defaultGhat;
      if (rawG) {
        const chk = validateGhat(rawG);
        if (chk.err) continue;
        gnum = chk.num;
      }
      extracted.push({ id, name, phone, email, ghat_number: gnum });
    }
    if (!extracted.length) throw new Error("Error in Excel file: No valid volunteer rows could be extracted.");
    return extracted;
  }

  function jsonResp(status, obj) {
    return new Response(JSON.stringify(obj), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  }

  async function handleStaticApi(urlStr, options) {
    const method = ((options && options.method) || "GET").toUpperCase();
    const headers = (options && options.headers) || {};
    const adminToken = headers["X-Admin-Token"] || headers["x-admin-token"] || "";
    const isAdmin = Boolean(adminToken && adminTokens.has(adminToken));
    const parsedUrl = new URL(urlStr, "http://local.sahaya");
    const path = parsedUrl.pathname;
    const role = parsedUrl.searchParams.get("role") || "user";

    let body = {};
    if (options && options.body) {
      try { body = JSON.parse(options.body); } catch (e) {}
    }

    const st = loadState();

    if (method === "GET" && path === "/api/state") {
      runWatchdog(st);
      if (role === "admin" && !isAdmin) return jsonResp(401, { error: "Admin login required." });

      const safeSettings = Object.assign({}, st.settings, {
        has_smtp_password: Boolean(st.settings.smtp_password),
        smtp_password: "",
      });

      const volsOut = st.volunteers.map(v => {
        const vc = Object.assign({}, v);
        const loc = Object.assign({}, v.location || {});
        const [gLat, gLng] = ghatCoords(Number(v.ghat_number));
        loc.distance_m = (loc.lat != null && loc.lng != null) ? haversineM(Number(loc.lat), Number(loc.lng), gLat, gLng) : null;
        vc.location = loc;
        vc.expected_password = `PG${v.ghat_number}`;
        return vc;
      });

      const reqsOut = st.requests.map(r => {
        const rc = Object.assign({}, r);
        if (role === "volunteer") delete rc.pickup_pin;
        return rc;
      });

      const ghatNums = Array.from(new Set([...st.volunteers.map(v => Number(v.ghat_number)), Number(st.settings.active_ghat)])).sort((a, b) => a - b);

      return jsonResp(200, {
        server_ts: nowTs(),
        server_time_str: fmtTime(),
        local_url: window.location.origin,
        lan_url: window.location.origin,
        min_ghat: MIN_GHAT,
        max_ghat: MAX_GHAT,
        ghat_numbers: ghatNums,
        services: SERVICE_TYPES,
        settings: safeSettings,
        volunteers: volsOut,
        requests: reqsOut,
        emails: st.emails,
        alerts: st.alerts,
      });
    }

    if (method === "POST" && path === "/api/admin/login") {
      if (String(body.admin_id || "").trim() !== ADMIN_ID || String(body.password || "").trim() !== ADMIN_PWD) {
        return jsonResp(401, { error: "Invalid Admin ID or Password." });
      }
      const tok = "tok_" + Math.random().toString(36).slice(2) + Date.now().toString(36);
      adminTokens.add(tok);
      return jsonResp(200, { ok: true, token: tok });
    }

    if (method === "POST" && path === "/api/admin/logout") {
      adminTokens.delete(adminToken);
      return jsonResp(200, { ok: true });
    }

    const adminOnly = [
      "/api/settings", "/api/test-email", "/api/volunteers", "/api/volunteers/upload-excel",
      "/api/admin/alert-volunteer", "/api/admin/force-reassign", "/api/admin/clear-unaccepted-alert", "/api/reset-demo",
    ];
    if ((method === "DELETE" || adminOnly.includes(path)) && !isAdmin) {
      return jsonResp(401, { error: "Admin login required." });
    }

    if (method === "POST" && path === "/api/settings") {
      const s = st.settings;
      if ("active_ghat" in body) {
        const chk = validateGhat(body.active_ghat);
        if (chk.err) return jsonResp(400, { error: chk.err });
        s.active_ghat = chk.num;
      }
      if ("expected_time_sec" in body) s.expected_time_sec = Math.max(10, Number(body.expected_time_sec) || 1800);
      if ("accept_timeout_sec" in body) s.accept_timeout_sec = Math.max(10, Number(body.accept_timeout_sec) || 60);
      if ("admin_email" in body) s.admin_email = String(body.admin_email || "").trim();
      if (body.smtp_user && String(body.smtp_user).trim()) s.smtp_user = String(body.smtp_user).trim();
      if (body.smtp_password) s.smtp_password = String(body.smtp_password).replace(/\s+/g, "");
      if ("smtp_enabled" in body) s.smtp_enabled = Boolean(body.smtp_enabled);
      if (s.smtp_user && s.smtp_password && body.smtp_enabled !== false) s.smtp_enabled = true;
      addAlert(st, "info", `Settings saved (Ghat ${s.active_ghat}, Work Timer: ${s.expected_time_sec}s, Accept Alert: ${s.accept_timeout_sec}s).`);
      saveState(st);
      return jsonResp(200, { ok: true });
    }

    if (method === "POST" && path === "/api/test-email") {
      const to = body.to || st.settings.admin_email;
      logEmail(st, to, "Admin", "Sahaya Pushkaralu 2027 — Test Email", "Logged in Outbox. Note: GitHub Pages is static HTML; run python app.py locally for live Gmail SMTP delivery.", "");
      saveState(st);
      return jsonResp(200, { ok: true, message: "Logged in Outbox (Run python app.py locally to send real Gmail SMTP)." });
    }

    if (method === "POST" && path === "/api/volunteers") {
      const items = Array.isArray(body.volunteers) ? body.volunteers : [body];
      const created = [];
      for (const item of items) {
        const chk = validateGhat(item.ghat_number != null ? item.ghat_number : st.settings.active_ghat);
        if (chk.err) return jsonResp(400, { error: chk.err });
        const name = String(item.name || "").trim(), phone = String(item.phone || "").trim();
        if (!name || !phone) continue;
        let vid = String(item.id || "").trim().toUpperCase();
        if (vid) {
          if (findVol(st, vid)) return jsonResp(400, { error: `Volunteer ID '${vid}' already exists.` });
        } else {
          vid = `VOL-${st.next_vol_num++}`;
        }
        const [gLat, gLng] = ghatCoords(chk.num);
        const vol = {
          id: vid, name, phone, email: String(item.email || "").trim() || `${vid.toLowerCase()}@example.com`,
          ghat_number: chk.num, status: "available", queue_order: maxQueueOrder(st) + 1,
          current_request_id: null, completed_count: 0, requeued_at_bottom: false,
          unaccepted_alert_active: false, unaccepted_alert_msg: "", unaccepted_count: 0, logged_in: false,
          location: { lat: gLat, lng: gLng, accuracy: null, source: "not_shared", landmark: `Ghat ${chk.num} — Waiting for GPS`, updated_at: nowTs() },
        };
        st.volunteers.push(vol);
        created.push(vol);
        addAlert(st, "success", `Added ${name} (ID: ${vid}, Password: PG${chk.num}) to Ghat ${chk.num}.`);
      }
      if (!created.length) return jsonResp(400, { error: "Volunteer name and phone are required." });
      saveState(st);
      return jsonResp(200, { ok: true, created });
    }

    if (method === "POST" && path === "/api/volunteers/upload-excel") {
      try {
        const defChk = validateGhat(body.default_ghat != null ? body.default_ghat : st.settings.active_ghat);
        const defGhat = defChk.err ? st.settings.active_ghat : defChk.num;
        const rows = await parseExcelJS(body.filename, body.file_base64, defGhat);
        const added = [], ghats = new Set();
        let dupes = 0;
        for (const item of rows) {
          let vid = item.id;
          if (vid) {
            if (findVol(st, vid)) { dupes++; continue; }
          } else {
            vid = `VOL-${st.next_vol_num++}`;
          }
          const [gLat, gLng] = ghatCoords(item.ghat_number);
          st.volunteers.push({
            id: vid, name: item.name, phone: item.phone, email: item.email || `${vid.toLowerCase()}@example.com`,
            ghat_number: item.ghat_number, status: "available", queue_order: maxQueueOrder(st) + 1,
            current_request_id: null, completed_count: 0, requeued_at_bottom: false,
            unaccepted_alert_active: false, unaccepted_alert_msg: "", unaccepted_count: 0, logged_in: false,
            location: { lat: gLat, lng: gLng, accuracy: null, source: "not_shared", landmark: `Ghat ${item.ghat_number} — Waiting for GPS`, updated_at: nowTs() },
          });
          added.push(vid);
          ghats.add(item.ghat_number);
        }
        if (!added.length) return jsonResp(400, { error: `Error in Excel file: All ${dupes} volunteer IDs already exist.` });
        addAlert(st, "success", `Excel Import (${body.filename}): Assigned ${added.length} volunteers.`);
        saveState(st);
        return jsonResp(200, { ok: true, added_count: added.length, skipped_duplicates: dupes, ghats: Array.from(ghats).sort((a, b) => a - b) });
      } catch (e) {
        return jsonResp(400, { error: e.message || "Error in Excel file: Unable to extract volunteer data." });
      }
    }

    if (method === "DELETE" && path.startsWith("/api/volunteers/")) {
      const vid = path.split("/").pop();
      const vol = findVol(st, vid);
      if (!vol) return jsonResp(404, { error: "Not found" });
      if (vol.status !== "available") return jsonResp(400, { error: "Volunteer is busy." });
      st.volunteers = st.volunteers.filter(v => v.id !== vol.id);
      addAlert(st, "info", `Removed ${vol.name} (${vol.id}).`);
      saveState(st);
      return jsonResp(200, { ok: true });
    }

    if (method === "POST" && path === "/api/requests") {
      const chk = validateGhat(body.ghat_number);
      if (chk.err) return jsonResp(400, { error: chk.err });
      const phone = String(body.pilgrim_phone || "").trim();
      const service = String(body.service_type || "").trim();
      if (!phone || !SERVICE_TYPES.includes(service)) return jsonResp(400, { error: "Valid phone number and service type are required." });

      if (!getNextAvailable(st, chk.num)) {
        addAlert(st, "warning", `${body.channel || "Online Booking"} at Ghat ${chk.num} (${phone}) — all volunteers are busy.`);
        saveState(st);
        return jsonResp(200, { ok: true, all_busy: true, ghat_number: chk.num, message: `All volunteers at Ghat ${chk.num} are busy right now. Please try again after sometime.` });
      }

      const ts = nowTs();
      const req = {
        id: `REQ-${st.next_req_num++}`,
        pilgrim_name: String(body.pilgrim_name || "").trim() || "IVR Pilgrim",
        pilgrim_phone: phone,
        pilgrim_email: String(body.pilgrim_email || "").trim(),
        service_type: service,
        ghat_number: chk.num,
        channel: String(body.channel || "Online Booking").trim(),
        pickup_pin: String(Math.floor(1000 + Math.random() * 9000)),
        pickup_verified: false, pickup_verified_at: null, pickup_verified_str: null,
        status: "pending_accept", assigned_volunteer_id: null, assigned_volunteer_name: null, assigned_volunteer_phone: null,
        tried_volunteer_ids: [], created_at: ts, created_at_str: fmtTime(ts),
        assigned_at: null, accepted_at: null, completed_at: null, unaccepted_alert_sent: false, overdue_alert_sent: false,
      };
      st.requests.unshift(req);
      assignTopVol(st, req);
      saveState(st);
      return jsonResp(200, { ok: true, all_busy: false, request: req });
    }

    if (method === "POST" && path === "/api/volunteer/login") {
      const vol = findVol(st, body.volunteer_id);
      if (!vol) return jsonResp(401, { error: `Volunteer ID '${body.volunteer_id}' not found.` });
      if (String(body.password || "").trim().toUpperCase() !== `PG${vol.ghat_number}`) {
        return jsonResp(401, { error: "Invalid password. Enter PG<GhatNumber> (e.g. PG101)." });
      }
      vol.logged_in = true;
      saveState(st);
      return jsonResp(200, { ok: true, volunteer: vol });
    }

    if (method === "POST" && path === "/api/volunteer/location") {
      const vol = findVol(st, body.volunteer_id);
      if (!vol) return jsonResp(404, { error: "Not found" });
      const [gLat, gLng] = ghatCoords(vol.ghat_number);
      const dist = haversineM(Number(body.lat), Number(body.lng), gLat, gLng);
      vol.logged_in = true;
      vol.location = {
        lat: Number(Number(body.lat).toFixed(6)), lng: Number(Number(body.lng).toFixed(6)),
        accuracy: body.accuracy || 10, source: body.source || "real_gps",
        landmark: body.landmark || (dist <= 500 ? `Ghat ${vol.ghat_number} (${dist}m)` : `Off-Ghat (${dist}m away)`),
        updated_at: nowTs(),
      };
      saveState(st);
      return jsonResp(200, { ok: true, location: vol.location });
    }

    if (method === "POST" && path === "/api/volunteer/accept") {
      const vol = findVol(st, body.volunteer_id), req = findReq(st, body.request_id);
      if (!vol || !req || req.assigned_volunteer_id !== vol.id || req.status !== "pending_accept") {
        return jsonResp(400, { error: "Request is no longer pending." });
      }
      const ts = nowTs();
      vol.status = "awaiting_pickup";
      vol.unaccepted_alert_active = false;
      vol.unaccepted_alert_msg = "";
      req.status = "awaiting_pickup";
      req.accepted_at = ts;
      req.accepted_at_str = fmtTime(ts);
      addAlert(st, "info", `${vol.name} accepted ${req.id} — awaiting Pickup PIN.`);
      if (req.pilgrim_email) {
        logEmail(st, req.pilgrim_email, "User", `Volunteer Assigned: ${vol.name} (${req.id}) — Pickup PIN: ${req.pickup_pin}`,
          `Namaskaram ${req.pilgrim_name},\n\nVolunteer: ${vol.name} (${vol.phone})\nGhat: Ghat ${req.ghat_number}\nPickup PIN: ${req.pickup_pin}`, req.id);
      }
      saveState(st);
      return jsonResp(200, { ok: true });
    }

    if (method === "POST" && path === "/api/volunteer/verify-pin") {
      const vol = findVol(st, body.volunteer_id), req = findReq(st, body.request_id);
      if (!vol || !req || req.assigned_volunteer_id !== vol.id || req.status !== "awaiting_pickup") {
        return jsonResp(400, { error: "No request awaiting PIN verification." });
      }
      if (String(body.pin || "").trim() !== String(req.pickup_pin)) {
        return jsonResp(400, { error: "Incorrect 4-digit PIN. Ask the pilgrim and try again." });
      }
      const ts = nowTs();
      req.pickup_verified = true;
      req.pickup_verified_at = ts;
      req.pickup_verified_str = fmtTime(ts);
      req.status = "in_progress";
      vol.status = "working";
      addAlert(st, "success", `Pickup PIN verified for ${req.id} by ${vol.name}. Duty timer started!`);
      saveState(st);
      return jsonResp(200, { ok: true });
    }

    if (method === "POST" && path === "/api/volunteer/complete") {
      const vol = findVol(st, body.volunteer_id), req = findReq(st, body.request_id);
      if (!vol || !req || req.assigned_volunteer_id !== vol.id || !["in_progress", "overdue"].includes(req.status)) {
        return jsonResp(400, { error: "Verify pickup PIN before completing work." });
      }
      const ts = nowTs();
      req.status = "completed";
      req.completed_at = ts;
      req.completed_at_str = fmtTime(ts);
      vol.status = "available";
      vol.current_request_id = null;
      vol.completed_count = (vol.completed_count || 0) + 1;
      vol.queue_order = maxQueueOrder(st) + 1;
      vol.requeued_at_bottom = true;
      addAlert(st, "success", `${vol.name} completed ${req.id} → moved to bottom of Ghat ${vol.ghat_number} queue.`);
      if (req.pilgrim_email) {
        logEmail(st, req.pilgrim_email, "User", `Assistance Completed (${req.id})`, `Namaskaram ${req.pilgrim_name},\n\nYour assistance with ${vol.name} is complete.`, req.id);
      }
      saveState(st);
      return jsonResp(200, { ok: true });
    }

    if (method === "POST" && path === "/api/admin/alert-volunteer") {
      const vol = findVol(st, body.volunteer_id);
      if (!vol) return jsonResp(404, { error: "Not found" });
      addAlert(st, "warning", `Admin sent alert email to ${vol.name}.`);
      logEmail(st, vol.email, "Volunteer", `[ADMIN ALERT] Status Check — Ghat ${vol.ghat_number}`, body.note || "Please report status.", vol.current_request_id || "");
      saveState(st);
      return jsonResp(200, { ok: true });
    }

    if (method === "POST" && path === "/api/admin/force-reassign") {
      const vol = findVol(st, body.volunteer_id);
      if (!vol || !vol.current_request_id) return jsonResp(400, { error: "No active task." });
      const req = findReq(st, vol.current_request_id);
      const nextVol = req ? getNextAvailable(st, req.ghat_number, [vol.id]) : null;
      if (!nextVol) return jsonResp(400, { error: `No other free volunteer available at Ghat ${req ? req.ghat_number : ""} right now.` });
      vol.status = "available";
      vol.current_request_id = null;
      vol.queue_order = maxQueueOrder(st) + 1;
      req.overdue_alert_sent = false;
      req.unaccepted_alert_sent = false;
      req.accepted_at = null;
      req.pickup_verified = false;
      req.pickup_verified_at = null;
      req.tried_volunteer_ids = [vol.id];
      addAlert(st, "warning", `Admin reassigned ${req.id} from ${vol.name} to ${nextVol.name}.`);
      assignTopVol(st, req);
      saveState(st);
      return jsonResp(200, { ok: true });
    }

    if (method === "POST" && path === "/api/admin/clear-unaccepted-alert") {
      const vol = findVol(st, body.volunteer_id);
      if (!vol) return jsonResp(404, { error: "Not found" });
      vol.unaccepted_alert_active = false;
      vol.unaccepted_alert_msg = "";
      addAlert(st, "info", `Admin dismissed unaccepted-request alert for ${vol.name} (${vol.id}).`);
      saveState(st);
      return jsonResp(200, { ok: true });
    }

    if (method === "POST" && path === "/api/reset-demo") {
      const fresh = defaultState(st.settings);
      saveState(fresh);
      return jsonResp(200, { ok: true });
    }

    return jsonResp(404, { error: "Not found" });
  }

  // Intercept /api/* requests and route to Python backend when running, else browser engine
  window.fetch = async function (input, init) {
    const urlStr = typeof input === "string" ? input : (input && input.url) || "";
    if (urlStr.startsWith("/api/")) {
      const mode = await detectBackend();
      if (mode === "python") {
        return realFetch(input, init);
      }
      return handleStaticApi(urlStr, init);
    }
    return realFetch(input, init);
  };
})();
