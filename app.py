"""
Sahaya — Godavari Pushkaralu 2027
Assistance Platform for Elderly & Differently Abled Pilgrims
Zero-dependency Python 3 web server (no pip install, no cloud DB).
Run ONLY on 1 Host Laptop: python app.py
"""

import base64
import csv
import io
import json
import math
import os
import xml.etree.ElementTree as ET
import zipfile
import random
import re
import secrets
import smtplib
import socket
import ssl
import threading
import time
import urllib.parse
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional, List, Dict, Tuple

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "data.json")

IST = timezone(timedelta(hours=5, minutes=30))
STATE_LOCK = threading.RLock()

MIN_GHAT = 101
MAX_GHAT = 625
ADMIN_ID = "Admin123"
ADMIN_PWD = "Admin@123"
ADMIN_TOKENS = set()

SERVICE_TYPES = [
    "Wheelchair",
    "Assistance",
    "Wheelchair + Bathing",
]


def now_ts() -> float:
    return time.time()


def fmt_ist(ts: Optional[float] = None) -> str:
    if ts is None:
        ts = time.time()
    return datetime.fromtimestamp(ts, IST).strftime("%I:%M:%S %p")


def get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def validate_ghat_number(val) -> Tuple[Optional[int], Optional[str]]:
    try:
        num = int(str(val).strip())
    except Exception:
        return None, f"Invalid Ghat number. Enter a number between {MIN_GHAT} and {MAX_GHAT}."
    if num < MIN_GHAT or num > MAX_GHAT:
        return None, f"Ghat number must be between {MIN_GHAT} and {MAX_GHAT} (cannot be below {MIN_GHAT} or above {MAX_GHAT})."
    return num, None


def ghat_coords(ghat_num: int) -> Tuple[float, float]:
    """Deterministic coordinates along the Godavari riverfront in Rajamahendravaram for Ghats 101-625."""
    offset = (ghat_num - 101) * 0.00012
    lat = round(16.9950 + offset, 6)
    lng = round(81.7720 - (offset * 0.15), 6)
    return lat, lng


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return int(round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))))


def generate_pickup_pin() -> str:
    return f"{random.randint(1000, 9999)}"


def _col_letters_to_index(ref: str) -> int:
    """Converts Excel cell reference like 'C12' to 0-based column index (2)."""
    letters = "".join(ch for ch in ref if ch.isalpha()).upper()
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def _read_xlsx_rows(raw_bytes: bytes) -> List[List[str]]:
    """Zero-dependency pure-Python .xlsx reader supporting shared strings, inline strings, numbers, and sparse cells."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except Exception:
        raise ValueError("Error in Excel file: File is corrupted or not a valid .xlsx Excel workbook.")

    with zf:
        names = set(zf.namelist())
        shared_strings: List[str] = []
        if "xl/sharedStrings.xml" in names:
            try:
                ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in ss_root.iter():
                    if si.tag.endswith("}si") or si.tag == "si":
                        parts = []
                        for t in si.iter():
                            if (t.tag.endswith("}t") or t.tag == "t") and t.text is not None:
                                parts.append(t.text)
                        shared_strings.append("".join(parts))
            except Exception:
                raise ValueError("Error in Excel file: Unable to read text table inside workbook.")

        sheet_path = None
        if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
            try:
                wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
                rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
                rel_map = {}
                for rel in rels_root.iter():
                    if rel.tag.endswith("}Relationship") or rel.tag == "Relationship":
                        rid = rel.attrib.get("Id")
                        target = rel.attrib.get("Target", "")
                        if rid and target:
                            target = target.lstrip("/")
                            if not target.startswith("xl/"):
                                target = "xl/" + target
                            rel_map[rid] = target

                sheets = []
                for sh in wb_root.iter():
                    if sh.tag.endswith("}sheet") or sh.tag == "sheet":
                        sh_name = sh.attrib.get("name", "")
                        rid = None
                        for k, v in sh.attrib.items():
                            if k.endswith("}id") or k == "r:id":
                                rid = v
                                break
                        if rid and rid in rel_map and rel_map[rid] in names:
                            sheets.append((sh_name, rel_map[rid]))

                for sh_name, sp in sheets:
                    if "volunteer" in sh_name.lower():
                        sheet_path = sp
                        break
                if not sheet_path and sheets:
                    sheet_path = sheets[0][1]
            except Exception:
                sheet_path = None

        if not sheet_path:
            candidates = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
            if not candidates:
                raise ValueError("Error in Excel file: No worksheet found inside the Excel file.")
            sheet_path = candidates[0]

        try:
            ws_root = ET.fromstring(zf.read(sheet_path))
        except Exception:
            raise ValueError("Error in Excel file: Worksheet data is damaged and cannot be extracted.")

        rows: List[List[str]] = []
        for row_el in ws_root.iter():
            if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
                continue
            row_map: Dict[int, str] = {}
            max_col = -1
            for c_el in row_el:
                if not (c_el.tag.endswith("}c") or c_el.tag == "c"):
                    continue
                ref = c_el.attrib.get("r", "")
                c_idx = _col_letters_to_index(ref) if ref else (max_col + 1)
                c_type = c_el.attrib.get("t", "")
                val = ""

                if c_type == "inlineStr":
                    parts = []
                    for t in c_el.iter():
                        if (t.tag.endswith("}t") or t.tag == "t") and t.text is not None:
                            parts.append(t.text)
                    val = "".join(parts)
                else:
                    v_el = None
                    for child in c_el:
                        if child.tag.endswith("}v") or child.tag == "v":
                            v_el = child
                            break
                    if v_el is not None and v_el.text is not None:
                        raw_v = v_el.text.strip()
                        if c_type == "s":
                            try:
                                val = shared_strings[int(raw_v)]
                            except Exception:
                                val = raw_v
                        else:
                            if re.fullmatch(r"\d+\.0+", raw_v):
                                val = raw_v.split(".")[0]
                            else:
                                val = raw_v

                row_map[c_idx] = val.strip()
                if c_idx > max_col:
                    max_col = c_idx

            if max_col >= 0:
                row_vals = [row_map.get(i, "") for i in range(max_col + 1)]
                if any(cell != "" for cell in row_vals):
                    rows.append(row_vals)

        return rows


def _read_csv_rows(raw_bytes: bytes) -> List[List[str]]:
    try:
        text = raw_bytes.decode("utf-8-sig")
    except Exception:
        try:
            text = raw_bytes.decode("latin-1")
        except Exception:
            raise ValueError("Error in Excel file: Unable to decode CSV file.")
    reader = csv.reader(io.StringIO(text))
    rows = []
    for r in reader:
        cleaned = [str(c).strip() for c in r]
        if any(c != "" for c in cleaned):
            rows.append(cleaned)
    return rows


def parse_volunteers_spreadsheet(filename: str, raw_bytes: bytes, default_ghat: int) -> Tuple[List[Dict], List[str]]:
    """Extracts validated volunteer records from .xlsx or .csv file bytes."""
    fname = (filename or "").lower().strip()
    if not raw_bytes or len(raw_bytes) < 4:
        raise ValueError("Error in Excel file: Uploaded file is empty.")

    if fname.endswith(".xlsx"):
        rows = _read_xlsx_rows(raw_bytes)
    elif fname.endswith(".csv"):
        rows = _read_csv_rows(raw_bytes)
    elif fname.endswith(".xls"):
        raise ValueError("Error in Excel file: Legacy .xls format is not supported. Save as .xlsx or .csv and upload again.")
    else:
        raise ValueError("Error in Excel file: Unsupported file type. Upload a valid .xlsx or .csv Excel file.")

    if len(rows) < 2:
        raise ValueError("Error in Excel file: File must contain a header row and at least one volunteer row.")

    def norm_hdr(h: str) -> str:
        return re.sub(r"[^a-z0-9]", "", h.lower())

    col_map: Dict[str, int] = {}
    header_row_idx = -1

    id_aliases = {"volunteerid", "volid", "id", "empid", "memberid"}
    name_aliases = {"name", "volunteername", "fullname", "membername", "volunteer"}
    phone_aliases = {"phone", "phonenumber", "mobile", "mobilenumber", "contact", "contactnumber", "tel"}
    email_aliases = {"email", "emailid", "emailaddress", "mail", "gmail"}
    ghat_aliases = {"ghat", "ghatnumber", "ghatno", "ghatnum", "ghatid"}

    for r_idx, r in enumerate(rows[:5]):
        found: Dict[str, int] = {}
        for c_idx, cell in enumerate(r):
            nh = norm_hdr(cell)
            if nh in id_aliases and "id" not in found:
                found["id"] = c_idx
            elif nh in name_aliases and "name" not in found:
                found["name"] = c_idx
            elif nh in phone_aliases and "phone" not in found:
                found["phone"] = c_idx
            elif nh in email_aliases and "email" not in found:
                found["email"] = c_idx
            elif nh in ghat_aliases and "ghat" not in found:
                found["ghat"] = c_idx
        if "name" in found and "phone" in found:
            col_map = found
            header_row_idx = r_idx
            break

    if header_row_idx == -1:
        raise ValueError(
            "Error in Excel file: Missing required columns ('Name' and 'Phone'). "
            "Expected headers: Volunteer ID, Name, Phone, Email, Ghat Number."
        )

    extracted: List[Dict] = []
    row_errors: List[str] = []

    for offset, r in enumerate(rows[header_row_idx + 1:], start=header_row_idx + 2):
        def get_col(key: str) -> str:
            idx = col_map.get(key)
            if idx is None or idx >= len(r):
                return ""
            return str(r[idx]).strip()

        name = get_col("name")
        phone = get_col("phone")
        email = get_col("email")
        vid = get_col("id").upper()
        raw_ghat = get_col("ghat")

        if not name and not phone and not email:
            continue
        if not name or not phone:
            row_errors.append(f"Row {offset}: missing Name or Phone")
            continue

        if raw_ghat:
            gnum, gerr = validate_ghat_number(raw_ghat)
            if gerr:
                row_errors.append(f"Row {offset}: invalid Ghat '{raw_ghat}' (must be 101–625)")
                continue
        else:
            gnum = int(default_ghat)

        extracted.append({
            "id": vid,
            "name": name,
            "phone": phone,
            "email": email,
            "ghat_number": gnum,
        })

    if not extracted:
        detail = f" ({row_errors[0]})" if row_errors else ""
        raise ValueError(f"Error in Excel file: No valid volunteer rows could be extracted{detail}.")

    return extracted, row_errors


def default_state(preserve_smtp: Optional[Dict] = None) -> Dict:
    ts = now_ts()
    settings = {
        "active_ghat": 101,
        "expected_time_sec": 1800,
        "accept_timeout_sec": 60,  # 1 minute alert to Admin if volunteer does not accept
        "helpline_number": "1800-2027-555",
        "admin_email": "admin.ghat101@example.com",
        "smtp_enabled": False,
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 587,
        "smtp_user": "",
        "smtp_password": "",
    }
    if preserve_smtp:
        for k in ("admin_email", "smtp_enabled", "smtp_host", "smtp_port", "smtp_user", "smtp_password"):
            if k in preserve_smtp:
                settings[k] = preserve_smtp[k]

    g_lat, g_lng = ghat_coords(101)
    volunteers = [
        {
            "id": "VOL-101",
            "name": "Ramesh Naidu",
            "phone": "+91 98480 11201",
            "email": "ramesh.volunteer@example.com",
            "ghat_number": 101,
            "status": "available",
            "queue_order": 1,
            "current_request_id": None,
            "completed_count": 2,
            "requeued_at_bottom": False,
            "unaccepted_alert_active": False,
            "unaccepted_alert_msg": "",
            "unaccepted_count": 0,
            "logged_in": False,
            "location": {
                "lat": round(g_lat + 0.0002, 6),
                "lng": round(g_lng + 0.0003, 6),
                "accuracy": 12,
                "source": "simulated",
                "landmark": "Ghat 101 — Main Entry",
                "updated_at": ts,
            },
        },
        {
            "id": "VOL-102",
            "name": "Lakshmi Devi",
            "phone": "+91 98480 11202",
            "email": "lakshmi.volunteer@example.com",
            "ghat_number": 101,
            "status": "available",
            "queue_order": 2,
            "current_request_id": None,
            "completed_count": 1,
            "requeued_at_bottom": False,
            "unaccepted_alert_active": False,
            "unaccepted_alert_msg": "",
            "unaccepted_count": 0,
            "logged_in": False,
            "location": {
                "lat": round(g_lat - 0.0001, 6),
                "lng": round(g_lng - 0.0002, 6),
                "accuracy": 14,
                "source": "simulated",
                "landmark": "Ghat 101 — Ramp Gate",
                "updated_at": ts,
            },
        },
        {
            "id": "VOL-103",
            "name": "Suresh Babu",
            "phone": "+91 98480 11203",
            "email": "suresh.volunteer@example.com",
            "ghat_number": 101,
            "status": "available",
            "queue_order": 3,
            "current_request_id": None,
            "completed_count": 0,
            "requeued_at_bottom": False,
            "unaccepted_alert_active": False,
            "unaccepted_alert_msg": "",
            "unaccepted_count": 0,
            "logged_in": False,
            "location": {
                "lat": g_lat,
                "lng": g_lng,
                "accuracy": 20,
                "source": "not_shared",
                "landmark": "Waiting for login GPS",
                "updated_at": ts,
            },
        },
        {
            "id": "VOL-104",
            "name": "Padma Kumari",
            "phone": "+91 98480 11204",
            "email": "padma.volunteer@example.com",
            "ghat_number": 101,
            "status": "available",
            "queue_order": 4,
            "current_request_id": None,
            "completed_count": 3,
            "requeued_at_bottom": False,
            "unaccepted_alert_active": False,
            "unaccepted_alert_msg": "",
            "unaccepted_count": 0,
            "logged_in": False,
            "location": {
                "lat": round(g_lat - 0.0002, 6),
                "lng": round(g_lng + 0.0001, 6),
                "accuracy": 10,
                "source": "simulated",
                "landmark": "Ghat 101 — Bathing Bay",
                "updated_at": ts,
            },
        },
    ]

    return {
        "next_req_num": 1001,
        "next_vol_num": 105,
        "settings": settings,
        "volunteers": volunteers,
        "requests": [],
        "emails": [],
        "alerts": [
            {
                "id": f"ALT-{int(ts)}",
                "level": "info",
                "message": "Ghat 101 ready with 4 volunteers (IDs VOL-101 to VOL-104, Password: PG101).",
                "time_str": fmt_ist(ts),
                "ts": ts,
            }
        ],
    }


def load_state() -> Dict:
    if not os.path.exists(DATA_FILE):
        st = default_state()
        save_state(st)
        return st
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            st = json.load(f)
        if not isinstance(st.get("settings", {}).get("active_ghat"), int):
            st = default_state(preserve_smtp=st.get("settings"))
            save_state(st)
        return st
    except Exception:
        st = default_state()
        save_state(st)
        return st


def save_state(state: Dict):
    tmp_path = DATA_FILE + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, DATA_FILE)


STATE = load_state()


def add_alert(level: str, message: str):
    ts = now_ts()
    STATE["alerts"].insert(
        0,
        {
            "id": f"ALT-{int(ts * 1000)}",
            "level": level,
            "message": message,
            "time_str": fmt_ist(ts),
            "ts": ts,
        },
    )
    STATE["alerts"] = STATE["alerts"][:60]


def _deliver_smtp_now(cfg: Dict, to_email: str, subject: str, body: str) -> Tuple[bool, str]:
    """Tries Gmail STARTTLS (587) and SSL (465) automatically; strips spaces from App Password."""
    smtp_user = str(cfg.get("smtp_user") or "").strip()
    smtp_pass = re.sub(r"\s+", "", str(cfg.get("smtp_password") or ""))
    host = str(cfg.get("smtp_host") or "smtp.gmail.com").strip()

    if not smtp_user or not smtp_pass:
        return False, "Missing Sender Gmail or 16-char App Password."
    if not to_email or "@" not in to_email:
        return False, "Invalid recipient email address."

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"Sahaya Pushkaralu 2027 <{smtp_user}>"
    msg["To"] = to_email
    msg.set_content(body)

    context = ssl.create_default_context()
    last_err = ""

    ports = [587, 465] if int(cfg.get("smtp_port") or 587) == 587 else [465, 587]
    for port in ports:
        try:
            if port == 465:
                with smtplib.SMTP_SSL(host, 465, context=context, timeout=12) as server:
                    server.login(smtp_user, smtp_pass)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(host, 587, timeout=12) as server:
                    server.ehlo()
                    server.starttls(context=context)
                    server.ehlo()
                    server.login(smtp_user, smtp_pass)
                    server.send_message(msg)
            return True, f"Sent via Gmail SMTP (port {port})"
        except smtplib.SMTPAuthenticationError:
            return (
                False,
                "Gmail rejected login. Enable 2-Step Verification and use a 16-character Google App Password (not your regular Gmail password).",
            )
        except Exception as exc:
            last_err = str(exc)

    return False, f"SMTP Connection Failed: {last_err}"


def send_email(to_email: str, recipient_role: str, subject: str, body: str, req_id: str = "", blocking: bool = False) -> Tuple[bool, str]:
    ts = now_ts()
    email_id = f"EML-{int(ts * 1000)}-{random.randint(10, 99)}"
    with STATE_LOCK:
        cfg = dict(STATE["settings"])
        can_send = bool(cfg.get("smtp_enabled") and cfg.get("smtp_user") and cfg.get("smtp_password") and to_email and "@" in to_email)
        record = {
            "id": email_id,
            "to": to_email or "-",
            "role": recipient_role,
            "subject": subject,
            "body": body,
            "req_id": req_id,
            "time_str": fmt_ist(ts),
            "ts": ts,
            "delivery_status": "Sending..." if can_send else "Logged (Enable Gmail SMTP to send live)",
        }
        STATE["emails"].insert(0, record)
        STATE["emails"] = STATE["emails"][:80]
        save_state(STATE)

    if not can_send:
        if blocking:
            return False, "Gmail SMTP is not enabled or Sender Gmail / App Password is missing."
        return False, record["delivery_status"]

    def _run():
        ok, status_msg = _deliver_smtp_now(cfg, to_email, subject, body)
        with STATE_LOCK:
            for item in STATE["emails"]:
                if item["id"] == email_id:
                    item["delivery_status"] = status_msg
                    break
            save_state(STATE)
        return ok, status_msg

    if blocking:
        return _run()
    threading.Thread(target=_run, daemon=True).start()
    return True, "Queued"


def find_volunteer(vol_id: str) -> Optional[Dict]:
    target = str(vol_id or "").strip().upper()
    for v in STATE["volunteers"]:
        if v["id"].upper() == target:
            return v
    return None


def find_request(req_id: str) -> Optional[Dict]:
    for r in STATE["requests"]:
        if r["id"] == req_id:
            return r
    return None


def max_queue_order() -> int:
    if not STATE["volunteers"]:
        return 0
    return max(v["queue_order"] for v in STATE["volunteers"])


def get_next_available_volunteer(ghat_number: int, exclude_ids: Optional[List[str]] = None) -> Optional[Dict]:
    exclude = set(exclude_ids or [])
    cands = [
        v for v in STATE["volunteers"]
        if int(v["ghat_number"]) == int(ghat_number) and v["status"] == "available" and v["id"] not in exclude
    ]
    if not cands:
        return None
    cands.sort(key=lambda x: x["queue_order"])
    return cands[0]


def notify_volunteer_assignment_email(vol: Dict, req: Dict):
    """Emails pilgrim booking details (Ghat number, phone, service) to the volunteer's email entered by Admin."""
    if not vol.get("email"):
        return
    send_email(
        to_email=vol["email"],
        recipient_role="Volunteer",
        subject=f"[NEW REQUEST] {req['id']} — Ghat {req['ghat_number']} ({req['service_type']})",
        body=(
            f"Namaskaram {vol['name']} ({vol['id']}),\n\n"
            f"A pilgrim assistance request has been assigned to you via {req['channel']}.\n\n"
            f"Request ID    : {req['id']}\n"
            f"Ghat Number   : Ghat {req['ghat_number']}\n"
            f"Service Needed: {req['service_type']}\n"
            f"Pilgrim Name  : {req['pilgrim_name']}\n"
            f"Pilgrim Phone : {req['pilgrim_phone']}\n\n"
            f"Action Required:\n"
            f"1. Log in to your Volunteer Portal (ID: {vol['id']}, Password: PG{vol['ghat_number']}) and click Accept within 1 minute.\n"
            f"2. Reach Ghat {req['ghat_number']} (call {req['pilgrim_phone']} if needed).\n"
            f"3. Ask the pilgrim for their 4-digit Pickup PIN and verify it to start the duty timer.\n\n"
            f"— Sahaya Pushkaralu 2027 Control Room"
        ),
        req_id=req["id"],
    )


def assign_request_to_top_volunteer(req: Dict) -> bool:
    vol = get_next_available_volunteer(req["ghat_number"], exclude_ids=req.get("tried_volunteer_ids", []))
    ts = now_ts()
    if vol is None:
        return False

    vol["status"] = "pending_accept"
    vol["current_request_id"] = req["id"]
    vol["requeued_at_bottom"] = False

    req["status"] = "pending_accept"
    req["assigned_volunteer_id"] = vol["id"]
    req["assigned_volunteer_name"] = vol["name"]
    req["assigned_volunteer_phone"] = vol["phone"]
    req["assigned_at"] = ts
    req["assigned_at_str"] = fmt_ist(ts)
    req["unaccepted_alert_sent"] = False
    if vol["id"] not in req["tried_volunteer_ids"]:
        req["tried_volunteer_ids"].append(vol["id"])

    add_alert("info", f"{req['id']} (Ghat {req['ghat_number']}) dispatched to {vol['name']} ({vol['id']}).")
    notify_volunteer_assignment_email(vol, req)
    return True


def run_watchdog_tick():
    ts = now_ts()
    changed = False
    pending_emails = []

    with STATE_LOCK:
        accept_timeout = int(STATE["settings"].get("accept_timeout_sec", 60))
        expected_time = int(STATE["settings"].get("expected_time_sec", 1800))
        admin_email = STATE["settings"].get("admin_email", "")

        # 1. Alert Admin if a free volunteer got a request and did NOT accept it within 1 min (accept_timeout)
        for req in STATE["requests"]:
            if req["status"] == "pending_accept" and req.get("assigned_at") and not req.get("unaccepted_alert_sent"):
                if (ts - req["assigned_at"]) >= accept_timeout:
                    old_vol = find_volunteer(req["assigned_volunteer_id"])
                    timeout_label = "1 minute" if accept_timeout == 60 else (f"{accept_timeout}s" if accept_timeout < 120 else f"{round(accept_timeout / 60, 1)} min")
                    req["unaccepted_alert_sent"] = True

                    if old_vol:
                        old_vol["unaccepted_alert_active"] = True
                        old_vol["unaccepted_count"] = int(old_vol.get("unaccepted_count", 0)) + 1
                        old_vol["unaccepted_alert_msg"] = (
                            f"Did not accept {req['id']} ({req['service_type']}) at Ghat {req['ghat_number']} within {timeout_label}."
                        )
                        loc = old_vol.get("location") or {}
                        loc_str = f"{loc.get('landmark', 'Unknown')} ({loc.get('lat', '-')}, {loc.get('lng', '-')})"

                        # Check if another free volunteer at this Ghat can immediately take the request
                        next_vol = get_next_available_volunteer(
                            req["ghat_number"], exclude_ids=req.get("tried_volunteer_ids", [])
                        )
                        reassigned_note = "No other free volunteer available — request is still awaiting acceptance."
                        if next_vol is not None:
                            old_vol["status"] = "available"
                            old_vol["current_request_id"] = None
                            old_vol["queue_order"] = max_queue_order() + 1
                            old_vol["requeued_at_bottom"] = False
                            assign_request_to_top_volunteer(req)
                            reassigned_note = f"Request automatically passed to {next_vol['name']} ({next_vol['id']})."

                        add_alert(
                            "danger",
                            f"NOT ACCEPTING REQUEST: {old_vol['name']} ({old_vol['id']}, {old_vol['phone']}) did not accept {req['id']} at Ghat {req['ghat_number']} for {timeout_label}! {reassigned_note}",
                        )

                        pending_emails.append((
                            admin_email,
                            "Admin",
                            f"[ADMIN ALERT] Volunteer {old_vol['name']} ({old_vol['id']}) Did Not Accept Request Within {timeout_label} — Ghat {req['ghat_number']}",
                            (
                                f"ADMIN ATTENTION REQUIRED — Volunteer Unresponsive on Incoming Request\n\n"
                                f"Volunteer {old_vol['name']} ({old_vol['id']}) was marked available at Ghat {req['ghat_number']}, "
                                f"received pilgrim request {req['id']}, and has NOT accepted it within {timeout_label}.\n\n"
                                f"Volunteer Details:\n"
                                f"  Name           : {old_vol['name']} ({old_vol['id']})\n"
                                f"  Phone          : {old_vol['phone']}\n"
                                f"  Last Known GPS : {loc_str}\n\n"
                                f"Waiting Pilgrim Details:\n"
                                f"  Request ID     : {req['id']} ({req['service_type']})\n"
                                f"  Pilgrim        : {req['pilgrim_name']} ({req['pilgrim_phone']})\n"
                                f"  Ghat Number    : Ghat {req['ghat_number']}\n\n"
                                f"Current Action   : {reassigned_note}\n\n"
                                f"Please check the Volunteer Block in the Admin Control Room to verify their live location or contact {old_vol['name']} directly at {old_vol['phone']}.\n\n"
                                f"— Sahaya Pushkaralu 2027 Automated Monitoring"
                            ),
                            req["id"],
                        ))
                    changed = True

        # 2. Overdue completion timer check — ONLY starts after 4-digit Pickup PIN is verified!
        for req in STATE["requests"]:
            if req["status"] == "in_progress" and req.get("pickup_verified_at") and not req.get("overdue_alert_sent"):
                elapsed = ts - req["pickup_verified_at"]
                if elapsed >= expected_time:
                    req["status"] = "overdue"
                    req["overdue_alert_sent"] = True
                    req["overdue_at"] = ts
                    vol = find_volunteer(req["assigned_volunteer_id"])
                    if vol:
                        vol["status"] = "overdue"
                    exp_label = f"{expected_time}s" if expected_time < 120 else f"{round(expected_time / 60, 1)} min"
                    vol_name = vol["name"] if vol else "Unknown"
                    vol_phone = vol["phone"] if vol else "-"
                    vol_email = vol["email"] if vol else ""
                    loc = vol["location"] if vol else {}
                    loc_str = f"{loc.get('landmark', 'Unknown')} ({loc.get('lat', '-')}, {loc.get('lng', '-')})"

                    add_alert("danger", f"TIME EXCEEDED: {vol_name} ({vol_phone}) on {req['id']} at Ghat {req['ghat_number']}.")

                    pending_emails.append((
                        admin_email,
                        "Admin",
                        f"[TIME EXCEEDED] {vol_name} — {req['id']} (Ghat {req['ghat_number']})",
                        (
                            f"URGENT: Volunteer {vol_name} ({vol_phone}) exceeded {exp_label} after pickup verification.\n\n"
                            f"Request ID : {req['id']}\n"
                            f"Ghat       : Ghat {req['ghat_number']}\n"
                            f"Pilgrim    : {req['pilgrim_name']} ({req['pilgrim_phone']})\n"
                            f"Service    : {req['service_type']}\n"
                            f"Last GPS   : {loc_str}\n\n"
                            f"Open the Volunteer Block on Admin Dashboard to check live location."
                        ),
                        req["id"],
                    ))

                    if vol_email:
                        pending_emails.append((
                            vol_email,
                            "Volunteer",
                            f"[TIME EXCEEDED] Update Status for {req['id']}",
                            (
                                f"Hello {vol_name},\n\n"
                                f"Expected time ({exp_label}) has exceeded for {req['id']} at Ghat {req['ghat_number']}.\n"
                                f"Please click 'Work Completed' once the pilgrim reaches the exit safely, or contact Admin."
                            ),
                            req["id"],
                        ))
                    changed = True

        if changed:
            save_state(STATE)

    for to_addr, role, subj, body, rid in pending_emails:
        send_email(to_addr, role, subj, body, req_id=rid)


def watchdog_loop():
    while True:
        try:
            run_watchdog_tick()
        except Exception as exc:
            print("Watchdog error:", exc)
        time.sleep(2)


class SahayaHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_bytes(self, status: int, content_type: str, data: bytes):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status: int, obj: Dict):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", data)

    def _send_file(self, path: str, content_type: str):
        if not os.path.exists(path):
            self._send_json(404, {"error": "Not found"})
            return
        with open(path, "rb") as f:
            self._send_bytes(200, content_type, f.read())

    def _read_json_body(self) -> Dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _is_admin_authed(self) -> bool:
        token = str(self.headers.get("X-Admin-Token", "")).strip()
        return bool(token and token in ADMIN_TOKENS)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            return self._send_file(os.path.join(BASE_DIR, "index.html"), "text/html; charset=utf-8")
        if path in ("/user", "/user.html"):
            return self._send_file(os.path.join(BASE_DIR, "user.html"), "text/html; charset=utf-8")
        if path in ("/admin", "/admin.html"):
            return self._send_file(os.path.join(BASE_DIR, "admin.html"), "text/html; charset=utf-8")
        if path in ("/volunteer", "/volunteer.html"):
            return self._send_file(os.path.join(BASE_DIR, "volunteer.html"), "text/html; charset=utf-8")
        if path in ("/style.css", "/static/style.css"):
            return self._send_file(os.path.join(BASE_DIR, "style.css"), "text/css; charset=utf-8")
        if path == "/api_bridge.js":
            return self._send_file(os.path.join(BASE_DIR, "api_bridge.js"), "application/javascript; charset=utf-8")
        if path == "/backdrop.js":
            return self._send_file(os.path.join(BASE_DIR, "backdrop.js"), "application/javascript; charset=utf-8")
        if path.startswith("/assets/"):
            rel_asset = os.path.basename(path)
            asset_full = os.path.join(BASE_DIR, "assets", rel_asset)
            ext = os.path.splitext(rel_asset)[1].lower()
            mime_map = {
                ".svg": "image/svg+xml; charset=utf-8",
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".webp": "image/webp",
            }
            return self._send_file(asset_full, mime_map.get(ext, "application/octet-stream"))
        if path == "/api/health":
            return self._send_json(200, {"ok": True, "backend": "python"})

        if path == "/api/state":
            run_watchdog_tick()
            role = qs.get("role", ["user"])[0]
            if role == "admin" and not self._is_admin_authed():
                return self._send_json(401, {"error": "Admin login required."})
            with STATE_LOCK:
                lan_ip = get_local_ip()
                port = self.server.server_port
                safe_settings = dict(STATE["settings"])
                safe_settings["has_smtp_password"] = bool(safe_settings.get("smtp_password"))
                safe_settings["smtp_password"] = ""

                vols_out = []
                for v in STATE["volunteers"]:
                    vc = dict(v)
                    loc = dict(v.get("location") or {})
                    g_lat, g_lng = ghat_coords(int(v["ghat_number"]))
                    if loc.get("lat") is not None and loc.get("lng") is not None:
                        loc["distance_m"] = haversine_m(float(loc["lat"]), float(loc["lng"]), g_lat, g_lng)
                    else:
                        loc["distance_m"] = None
                    vc["location"] = loc
                    vc["expected_password"] = f"PG{v['ghat_number']}"
                    vc["unaccepted_alert_active"] = bool(v.get("unaccepted_alert_active", False))
                    vc["unaccepted_alert_msg"] = v.get("unaccepted_alert_msg", "")
                    vc["unaccepted_count"] = int(v.get("unaccepted_count", 0))
                    vols_out.append(vc)

                reqs_out = []
                for r in STATE["requests"]:
                    rc = dict(r)
                    if role == "volunteer":
                        rc.pop("pickup_pin", None)
                    reqs_out.append(rc)

                ghat_numbers_present = sorted(list({int(v["ghat_number"]) for v in STATE["volunteers"]} | {int(STATE["settings"]["active_ghat"])}))

                return self._send_json(
                    200,
                    {
                        "server_ts": now_ts(),
                        "server_time_str": fmt_ist(),
                        "local_url": f"http://localhost:{port}",
                        "lan_url": f"http://{lan_ip}:{port}",
                        "min_ghat": MIN_GHAT,
                        "max_ghat": MAX_GHAT,
                        "ghat_numbers": ghat_numbers_present,
                        "services": SERVICE_TYPES,
                        "settings": safe_settings,
                        "volunteers": vols_out,
                        "requests": reqs_out,
                        "emails": STATE["emails"],
                        "alerts": STATE["alerts"],
                    },
                )

        return self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        try:
            body = self._read_json_body()
        except Exception:
            return self._send_json(400, {"error": "Invalid JSON"})

        # 0. Admin Login & Logout
        if path == "/api/admin/login":
            aid = str(body.get("admin_id", "")).strip()
            apwd = str(body.get("password", "")).strip()
            if aid != ADMIN_ID or apwd != ADMIN_PWD:
                return self._send_json(401, {"error": "Invalid Admin ID or Password."})
            token = secrets.token_hex(24)
            ADMIN_TOKENS.add(token)
            return self._send_json(200, {"ok": True, "token": token})

        if path == "/api/admin/logout":
            token = str(self.headers.get("X-Admin-Token", "")).strip()
            ADMIN_TOKENS.discard(token)
            return self._send_json(200, {"ok": True})

        # Enforce Admin auth on admin-only routes
        if path in (
            "/api/settings",
            "/api/test-email",
            "/api/volunteers",
            "/api/volunteers/upload-excel",
            "/api/admin/alert-volunteer",
            "/api/admin/force-reassign",
            "/api/admin/clear-unaccepted-alert",
            "/api/reset-demo",
        ) and not self._is_admin_authed():
            return self._send_json(401, {"error": "Admin login required."})

        # 1. Update Settings
        if path == "/api/settings":
            with STATE_LOCK:
                s = STATE["settings"]
                if "active_ghat" in body:
                    gnum, err = validate_ghat_number(body["active_ghat"])
                    if err:
                        return self._send_json(400, {"error": err})
                    s["active_ghat"] = gnum
                if "expected_time_sec" in body:
                    s["expected_time_sec"] = max(10, int(body["expected_time_sec"]))
                if "accept_timeout_sec" in body:
                    s["accept_timeout_sec"] = max(10, int(body["accept_timeout_sec"]))
                if "helpline_number" in body:
                    s["helpline_number"] = str(body["helpline_number"]).strip() or "1800-2027-555"
                if "admin_email" in body:
                    s["admin_email"] = str(body["admin_email"]).strip()
                if "smtp_host" in body:
                    s["smtp_host"] = str(body["smtp_host"]).strip() or "smtp.gmail.com"
                if "smtp_port" in body:
                    s["smtp_port"] = int(body["smtp_port"] or 587)
                if body.get("clear_smtp"):
                    s["smtp_user"] = ""
                    s["smtp_password"] = ""
                    s["smtp_enabled"] = False
                else:
                    if "smtp_user" in body and str(body["smtp_user"]).strip():
                        s["smtp_user"] = str(body["smtp_user"]).strip()
                    if body.get("smtp_password"):
                        s["smtp_password"] = re.sub(r"\s+", "", str(body["smtp_password"]))
                    if "smtp_enabled" in body:
                        s["smtp_enabled"] = bool(body["smtp_enabled"])
                    # Auto-enable live Gmail whenever both email & app password are present
                    if s.get("smtp_user") and s.get("smtp_password") and body.get("smtp_enabled") is not False:
                        s["smtp_enabled"] = True
                add_alert("info", f"Settings saved (Ghat {s['active_ghat']}, Work Timer: {s['expected_time_sec']}s, Accept Alert: {s['accept_timeout_sec']}s, SMTP: {'ON' if s['smtp_enabled'] else 'OFF'}).")
                save_state(STATE)
            return self._send_json(200, {"ok": True})

        # 2. Test Email
        if path == "/api/test-email":
            with STATE_LOCK:
                to_addr = str(body.get("to") or STATE["settings"].get("admin_email") or "").strip()
            ok, msg = send_email(
                to_email=to_addr,
                recipient_role="Admin",
                subject="Sahaya Pushkaralu 2027 — SMTP Verification Email",
                body="Success! Your Python Gmail SMTP configuration is working properly for Sahaya Pushkaralu 2027.",
                blocking=True,
            )
            return self._send_json(200 if ok else 400, {"ok": ok, "message": msg})

        # 3. Admin Adds Volunteer(s)
        if path == "/api/volunteers":
            items = body.get("volunteers") if isinstance(body.get("volunteers"), list) else [body]
            created = []
            with STATE_LOCK:
                for item in items:
                    name = str(item.get("name", "")).strip()
                    phone = str(item.get("phone", "")).strip()
                    email = str(item.get("email", "")).strip()
                    raw_ghat = item.get("ghat_number", STATE["settings"]["active_ghat"])
                    gnum, err = validate_ghat_number(raw_ghat)
                    if err:
                        return self._send_json(400, {"error": err})
                    if not name or not phone:
                        continue

                    custom_id = str(item.get("id", "")).strip().upper()
                    if custom_id:
                        if find_volunteer(custom_id):
                            return self._send_json(400, {"error": f"Volunteer ID '{custom_id}' already exists."})
                        vid = custom_id
                    else:
                        vid = f"VOL-{STATE['next_vol_num']}"
                        STATE["next_vol_num"] += 1

                    g_lat, g_lng = ghat_coords(gnum)
                    ts = now_ts()
                    vol = {
                        "id": vid,
                        "name": name,
                        "phone": phone,
                        "email": email or f"{vid.lower()}@example.com",
                        "ghat_number": gnum,
                        "status": "available",
                        "queue_order": max_queue_order() + 1,
                        "current_request_id": None,
                        "completed_count": 0,
                        "requeued_at_bottom": False,
                        "unaccepted_alert_active": False,
                        "unaccepted_alert_msg": "",
                        "unaccepted_count": 0,
                        "logged_in": False,
                        "location": {
                            "lat": g_lat,
                            "lng": g_lng,
                            "accuracy": None,
                            "source": "not_shared",
                            "landmark": f"Ghat {gnum} — Waiting for GPS",
                            "updated_at": ts,
                        },
                    }
                    STATE["volunteers"].append(vol)
                    created.append(vol)
                    add_alert("success", f"Added {name} (ID: {vid}, Password: PG{gnum}) to Ghat {gnum}.")
                save_state(STATE)
            if not created:
                return self._send_json(400, {"error": "Volunteer name and phone are required."})
            return self._send_json(200, {"ok": True, "created": created})


        # 3b. Admin Uploads Excel (.xlsx / .csv) Volunteer List
        if path == "/api/volunteers/upload-excel":
            filename = str(body.get("filename", "")).strip()
            b64_data = str(body.get("file_base64", "")).strip()
            default_ghat_raw = body.get("default_ghat", STATE["settings"]["active_ghat"])
            default_ghat, gerr = validate_ghat_number(default_ghat_raw)
            if gerr:
                default_ghat = int(STATE["settings"]["active_ghat"])

            if not b64_data:
                return self._send_json(400, {"error": "Error in Excel file: No file data received."})
            try:
                raw_bytes = base64.b64decode(b64_data)
            except Exception:
                return self._send_json(400, {"error": "Error in Excel file: Could not decode uploaded file."})

            try:
                parsed_rows, row_warnings = parse_volunteers_spreadsheet(filename, raw_bytes, default_ghat)
            except ValueError as exc:
                return self._send_json(400, {"error": str(exc)})
            except Exception as exc:
                return self._send_json(400, {"error": f"Error in Excel file: Unable to extract volunteer data ({exc})."})

            added = []
            skipped_dupes = []
            ghats_touched = set()

            with STATE_LOCK:
                for item in parsed_rows:
                    vid = item["id"]
                    if vid:
                        if find_volunteer(vid):
                            skipped_dupes.append(vid)
                            continue
                    else:
                        vid = f"VOL-{STATE['next_vol_num']}"
                        STATE["next_vol_num"] += 1

                    gnum = int(item["ghat_number"])
                    g_lat, g_lng = ghat_coords(gnum)
                    ts = now_ts()
                    vol = {
                        "id": vid,
                        "name": item["name"],
                        "phone": item["phone"],
                        "email": item["email"] or f"{vid.lower()}@example.com",
                        "ghat_number": gnum,
                        "status": "available",
                        "queue_order": max_queue_order() + 1,
                        "current_request_id": None,
                        "completed_count": 0,
                        "requeued_at_bottom": False,
                        "unaccepted_alert_active": False,
                        "unaccepted_alert_msg": "",
                        "unaccepted_count": 0,
                        "logged_in": False,
                        "location": {
                            "lat": g_lat,
                            "lng": g_lng,
                            "accuracy": None,
                            "source": "not_shared",
                            "landmark": f"Ghat {gnum} — Waiting for GPS",
                            "updated_at": ts,
                        },
                    }
                    STATE["volunteers"].append(vol)
                    added.append(vol)
                    ghats_touched.add(gnum)

                if not added:
                    if skipped_dupes:
                        return self._send_json(
                            400,
                            {"error": f"Error in Excel file: All {len(skipped_dupes)} volunteer IDs in this sheet already exist."},
                        )
                    return self._send_json(400, {"error": "Error in Excel file: No new volunteers could be imported."})

                ghat_list_str = ", ".join(f"Ghat {g}" for g in sorted(ghats_touched))
                add_alert("success", f"Excel Import ({filename}): Assigned {len(added)} volunteers to {ghat_list_str}.")
                save_state(STATE)

            return self._send_json(
                200,
                {
                    "ok": True,
                    "added_count": len(added),
                    "skipped_duplicates": len(skipped_dupes),
                    "warnings": row_warnings[:5],
                    "ghats": sorted(list(ghats_touched)),
                },
            )

        # 4. Pilgrim Creates Request (Online Booking OR IVR Call) — NO User Waiting Queue!
        if path == "/api/requests":
            gnum, err = validate_ghat_number(body.get("ghat_number"))
            if err:
                return self._send_json(400, {"error": err})

            name = str(body.get("pilgrim_name", "")).strip() or "IVR Pilgrim"
            phone = str(body.get("pilgrim_phone", "")).strip()
            email = str(body.get("pilgrim_email", "")).strip()
            service = str(body.get("service_type", "")).strip()
            channel = str(body.get("channel", "Online Booking")).strip()

            if not phone or service not in SERVICE_TYPES:
                return self._send_json(400, {"error": "Valid phone number and service type are required."})

            with STATE_LOCK:
                # Immediately check if any volunteer is free at this Ghat (for BOTH Online Booking & IVR)
                if get_next_available_volunteer(gnum) is None:
                    add_alert(
                        "warning",
                        f"{channel} at Ghat {gnum} ({phone}) — all volunteers are busy; user asked to try again after sometime.",
                    )
                    save_state(STATE)
                    return self._send_json(
                        200,
                        {
                            "ok": True,
                            "all_busy": True,
                            "ghat_number": gnum,
                            "message": f"All volunteers at Ghat {gnum} are busy right now. Please try again after sometime.",
                        },
                    )

                ts = now_ts()
                req_id = f"REQ-{STATE['next_req_num']}"
                STATE["next_req_num"] += 1
                pin = generate_pickup_pin()
                req = {
                    "id": req_id,
                    "pilgrim_name": name,
                    "pilgrim_phone": phone,
                    "pilgrim_email": email,
                    "service_type": service,
                    "ghat_number": gnum,
                    "channel": channel,
                    "pickup_pin": pin,
                    "pickup_verified": False,
                    "pickup_verified_at": None,
                    "pickup_verified_str": None,
                    "status": "pending_accept",
                    "assigned_volunteer_id": None,
                    "assigned_volunteer_name": None,
                    "assigned_volunteer_phone": None,
                    "tried_volunteer_ids": [],
                    "created_at": ts,
                    "created_at_str": fmt_ist(ts),
                    "assigned_at": None,
                    "accepted_at": None,
                    "completed_at": None,
                    "unaccepted_alert_sent": False,
                    "overdue_alert_sent": False,
                }
                STATE["requests"].insert(0, req)
                assigned = assign_request_to_top_volunteer(req)
                if not assigned:
                    STATE["requests"].pop(0)
                    save_state(STATE)
                    return self._send_json(
                        200,
                        {
                            "ok": True,
                            "all_busy": True,
                            "ghat_number": gnum,
                            "message": f"All volunteers at Ghat {gnum} are busy right now. Please try again after sometime.",
                        },
                    )
                save_state(STATE)

            return self._send_json(200, {"ok": True, "all_busy": False, "request": req})

        # 5. Volunteer Login (Strict ID + Password = PG<ghat_number>)
        if path == "/api/volunteer/login":
            vol_id = str(body.get("volunteer_id", "")).strip().upper()
            password = str(body.get("password", "")).strip().upper()
            with STATE_LOCK:
                vol = find_volunteer(vol_id)
                if not vol:
                    return self._send_json(401, {"error": f"Volunteer ID '{vol_id}' not found. Check ID assigned by Admin."})
                expected_pwd = f"PG{vol['ghat_number']}"
                if password != expected_pwd:
                    return self._send_json(401, {"error": "Invalid password. Enter your Ghat password as PG<GhatNumber> (e.g. PG101)."})
                vol["logged_in"] = True
                save_state(STATE)
                return self._send_json(200, {"ok": True, "volunteer": vol})

        # 6. Volunteer Live GPS Location Update
        if path == "/api/volunteer/location":
            vol_id = str(body.get("volunteer_id", "")).strip()
            with STATE_LOCK:
                vol = find_volunteer(vol_id)
                if not vol:
                    return self._send_json(404, {"error": "Volunteer not found."})
                lat = float(body["lat"])
                lng = float(body["lng"])
                g_lat, g_lng = ghat_coords(int(vol["ghat_number"]))
                dist = haversine_m(lat, lng, g_lat, g_lng)
                landmark = body.get("landmark") or (
                    f"Ghat {vol['ghat_number']} ({dist}m)" if dist <= 500 else f"Off-Ghat ({dist}m away)"
                )
                vol["logged_in"] = True
                vol["location"] = {
                    "lat": round(lat, 6),
                    "lng": round(lng, 6),
                    "accuracy": body.get("accuracy", 10),
                    "source": body.get("source", "real_gps"),
                    "landmark": landmark,
                    "updated_at": now_ts(),
                }
                save_state(STATE)
                return self._send_json(200, {"ok": True, "location": vol["location"]})

        # 7. Volunteer Accepts Request -> Moves to awaiting_pickup (Timer starts after PIN verification)
        if path == "/api/volunteer/accept":
            vol_id = str(body.get("volunteer_id", "")).strip()
            req_id = str(body.get("request_id", "")).strip()
            with STATE_LOCK:
                vol = find_volunteer(vol_id)
                req = find_request(req_id)
                if not vol or not req or req["assigned_volunteer_id"] != vol["id"] or req["status"] != "pending_accept":
                    return self._send_json(400, {"error": "Request is no longer pending."})
                ts = now_ts()
                vol["status"] = "awaiting_pickup"
                vol["unaccepted_alert_active"] = False
                vol["unaccepted_alert_msg"] = ""
                req["status"] = "awaiting_pickup"
                req["accepted_at"] = ts
                req["accepted_at_str"] = fmt_ist(ts)
                add_alert("info", f"{vol['name']} accepted {req['id']} — heading to Ghat {req['ghat_number']} for PIN verification.")
                save_state(STATE)

            if req.get("pilgrim_email"):
                send_email(
                    to_email=req["pilgrim_email"],
                    recipient_role="User",
                    subject=f"Volunteer Assigned: {vol['name']} ({req['id']}) — Pickup PIN: {req['pickup_pin']}",
                    body=(
                        f"Namaskaram {req['pilgrim_name']},\n\n"
                        f"Volunteer Assigned : {vol['name']} ({vol['id']})\n"
                        f"Volunteer Phone    : {vol['phone']}\n"
                        f"Ghat Number        : Ghat {req['ghat_number']}\n"
                        f"Service            : {req['service_type']}\n"
                        f"Your 4-Digit PIN   : {req['pickup_pin']}\n\n"
                        f"Please share PIN {req['pickup_pin']} with {vol['name']} when they meet you to confirm pickup."
                    ),
                    req_id=req["id"],
                )
            return self._send_json(200, {"ok": True})

        # 8. Volunteer Verifies 4-Digit Pickup PIN -> STARTS THE DUTY TIMER!
        if path == "/api/volunteer/verify-pin":
            vol_id = str(body.get("volunteer_id", "")).strip()
            req_id = str(body.get("request_id", "")).strip()
            entered_pin = str(body.get("pin", "")).strip()
            with STATE_LOCK:
                vol = find_volunteer(vol_id)
                req = find_request(req_id)
                if not vol or not req or req["assigned_volunteer_id"] != vol["id"] or req["status"] != "awaiting_pickup":
                    return self._send_json(400, {"error": "No request awaiting PIN verification."})
                if entered_pin != str(req["pickup_pin"]):
                    return self._send_json(400, {"error": "Incorrect 4-digit PIN. Ask the pilgrim and try again."})
                ts = now_ts()
                req["pickup_verified"] = True
                req["pickup_verified_at"] = ts
                req["pickup_verified_str"] = fmt_ist(ts)
                req["status"] = "in_progress"
                vol["status"] = "working"
                add_alert("success", f"Pickup PIN verified for {req['id']} by {vol['name']}. Duty timer started!")
                save_state(STATE)
            return self._send_json(200, {"ok": True})

        # 9. Volunteer Completes Work -> Re-queued at BOTTOM of FIFO Queue
        if path == "/api/volunteer/complete":
            vol_id = str(body.get("volunteer_id", "")).strip()
            req_id = str(body.get("request_id", "")).strip()
            with STATE_LOCK:
                vol = find_volunteer(vol_id)
                req = find_request(req_id)
                if not vol or not req or req["assigned_volunteer_id"] != vol["id"] or req["status"] not in ("in_progress", "overdue"):
                    return self._send_json(400, {"error": "Verify pickup PIN before completing work."})
                ts = now_ts()
                req["status"] = "completed"
                req["completed_at"] = ts
                req["completed_at_str"] = fmt_ist(ts)

                vol["status"] = "available"
                vol["current_request_id"] = None
                vol["completed_count"] = int(vol.get("completed_count", 0)) + 1
                vol["queue_order"] = max_queue_order() + 1
                vol["requeued_at_bottom"] = True

                add_alert("success", f"{vol['name']} completed {req['id']} → moved to bottom of Ghat {vol['ghat_number']} queue.")
                save_state(STATE)

            if req.get("pilgrim_email"):
                send_email(
                    to_email=req["pilgrim_email"],
                    recipient_role="User",
                    subject=f"Assistance Completed ({req['id']})",
                    body=f"Namaskaram {req['pilgrim_name']},\n\nYour assistance at Ghat {req['ghat_number']} with {vol['name']} is complete. Safe journey!",
                    req_id=req["id"],
                )
            return self._send_json(200, {"ok": True})

        # 10. Admin Manual Alert Email
        if path == "/api/admin/alert-volunteer":
            vol_id = str(body.get("volunteer_id", "")).strip()
            note = str(body.get("note", "Please report your current status to Admin immediately.")).strip()
            with STATE_LOCK:
                vol = find_volunteer(vol_id)
                if not vol:
                    return self._send_json(404, {"error": "Volunteer not found."})
                add_alert("warning", f"Admin sent alert email to {vol['name']}.")
                save_state(STATE)
            send_email(
                to_email=vol["email"],
                recipient_role="Volunteer",
                subject=f"[ADMIN ALERT] Status Check — Ghat {vol['ghat_number']}",
                body=f"Hello {vol['name']},\n\n{note}",
                req_id=vol.get("current_request_id") or "",
            )
            return self._send_json(200, {"ok": True})

        # 11. Admin Force Reassign (only if another free volunteer exists)
        if path == "/api/admin/force-reassign":
            vol_id = str(body.get("volunteer_id", "")).strip()
            with STATE_LOCK:
                vol = find_volunteer(vol_id)
                if not vol or not vol.get("current_request_id"):
                    return self._send_json(400, {"error": "No active task."})
                req = find_request(vol["current_request_id"])
                if not req:
                    return self._send_json(400, {"error": "Request not found."})
                next_vol = get_next_available_volunteer(req["ghat_number"], exclude_ids=[vol["id"]])
                if not next_vol:
                    return self._send_json(400, {"error": f"No other free volunteer available at Ghat {req['ghat_number']} right now."})
                vol["status"] = "available"
                vol["current_request_id"] = None
                vol["queue_order"] = max_queue_order() + 1
                req["overdue_alert_sent"] = False
                req["unaccepted_alert_sent"] = False
                req["accepted_at"] = None
                req["pickup_verified"] = False
                req["pickup_verified_at"] = None
                req["tried_volunteer_ids"] = [vol["id"]]
                add_alert("warning", f"Admin reassigned {req['id']} from {vol['name']} to {next_vol['name']}.")
                assign_request_to_top_volunteer(req)
                save_state(STATE)
            return self._send_json(200, {"ok": True})

        # 12. Admin Dismisses Unaccepted Request Alert
        if path == "/api/admin/clear-unaccepted-alert":
            vol_id = str(body.get("volunteer_id", "")).strip()
            with STATE_LOCK:
                vol = find_volunteer(vol_id)
                if not vol:
                    return self._send_json(404, {"error": "Volunteer not found."})
                vol["unaccepted_alert_active"] = False
                vol["unaccepted_alert_msg"] = ""
                add_alert("info", f"Admin dismissed unaccepted-request alert for {vol['name']} ({vol['id']}).")
                save_state(STATE)
            return self._send_json(200, {"ok": True})

        # 13. Reset Demo
        if path == "/api/reset-demo":
            with STATE_LOCK:
                preserved = dict(STATE["settings"])
                new_st = default_state(preserve_smtp=preserved)
                STATE.clear()
                STATE.update(new_st)
                save_state(STATE)
            return self._send_json(200, {"ok": True})

        return self._send_json(404, {"error": "Not found"})

    def do_DELETE(self):
        path = urllib.parse.urlparse(self.path).path
        if not self._is_admin_authed():
            return self._send_json(401, {"error": "Admin login required."})
        if path.startswith("/api/volunteers/"):
            vol_id = path.split("/")[-1]
            with STATE_LOCK:
                vol = find_volunteer(vol_id)
                if not vol:
                    return self._send_json(404, {"error": "Not found"})
                if vol["status"] != "available":
                    return self._send_json(400, {"error": "Volunteer is busy."})
                STATE["volunteers"] = [v for v in STATE["volunteers"] if v["id"] != vol["id"]]
                add_alert("info", f"Removed {vol['name']} ({vol['id']}).")
                save_state(STATE)
            return self._send_json(200, {"ok": True})
        return self._send_json(404, {"error": "Not found"})


def start_server(port: int = 5000):
    threading.Thread(target=watchdog_loop, daemon=True).start()
    server = ThreadingHTTPServer(("0.0.0.0", port), SahayaHandler)
    lan_ip = get_local_ip()
    print("=" * 64)
    print("  SAHAYA — GODAVARI PUSHKARALU 2027 (SERVER RUNNING)")
    print("=" * 64)
    print(f"  Host Laptop (Admin)    : http://localhost:{port}/admin")
    print(f"  Laptop 2 (Volunteer)   : http://{lan_ip}:{port}/volunteer")
    print(f"  Laptop 3 / Phone (User): http://{lan_ip}:{port}/user")
    print("-" * 64)
    print("  Default Ghat 101 Login : ID = VOL-101  |  Password = PG101")
    print("  Put the User Network URL above into your separate QR code.")
    print("=" * 64)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        server.server_close()


if __name__ == "__main__":
    start_server(int(os.environ.get("PORT", "5000")))
