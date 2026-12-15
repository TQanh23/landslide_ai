"""Text of the m16_10 test notifications (artifacts/decisions/m16_10_plan.md section 1).

Zalo: Vietnamese with diacritics. SMS: no diacritics and at most 160 GSM-7 units, so that it fits one SMS segment
(Vietnamese diacritics would force UCS-2, 70 characters per segment). Every text carries the test prefix and the
sentence that it is not an official warning (invariant 5).
"""
import unicodedata
from pathlib import Path

import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[2]
WARNING_CONFIG = REPO / "config" / "warning_config.yaml"
NOT_OFFICIAL_VI = "Dữ liệu mô phỏng, không phải cảnh báo chính thức."
NOT_OFFICIAL_SMS = "Du lieu mo phong, khong phai canh bao chinh thuc."
SMS_MAX = 160
# GSM 03.38 basic set (without the escape) and the extension characters that cost two units
_GSM_BASIC = set("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                 "ÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")
_GSM_EXT = set("^{}\\[~]|€\f")


def level_names() -> dict:
    """{code: Vietnamese name} from config/warning_config.yaml."""
    cfg = yaml.safe_load(WARNING_CONFIG.read_text(encoding="utf-8"))["warning_engine"]["levels"]
    return {lv["code"]: lv["name"] for lv in cfg}


def strip_diacritics(text: str) -> str:
    """Vietnamese -> ASCII (đ -> d, Đ -> D, other marks dropped)."""
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).encode("ascii", "ignore").decode("ascii")


def gsm7_length(text: str):
    """Length in GSM-7 units, or None if a character is outside GSM-7 (the SMS would be sent as UCS-2)."""
    n = 0
    for c in text:
        if c in _GSM_BASIC:
            n += 1
        elif c in _GSM_EXT:
            n += 2
        else:
            return None
    return n


def local_time(ts, offset_h: float = 7) -> pd.Timestamp:
    ts = pd.Timestamp(ts)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return (ts + pd.Timedelta(hours=offset_h)).tz_localize(None)


def zalo_text(ev: dict, prefix: str = "[THU NGHIEM]", offset_h: float = 7, names: dict = None) -> str:
    """Vietnamese text of one event (a row of events.alert_events as a dict)."""
    names = names or level_names()
    t = local_time(ev["timestamp"], offset_h).strftime("%d/%m/%Y %H:%M")
    where = f"nút {ev['node_id']}" + (f", vị trí {ev['site_id']}" if ev.get("site_id") else "")
    scen = f" Kịch bản {ev['scenario']}." if ev.get("scenario") else ""
    prev = ev.get("prev_level") or "không có"
    if ev["kind"] == "DEGRADED":
        body = f"{where} chuyển sang NODE_DEGRADED (dữ liệu nút không dùng được) lúc {t} giờ VN."
    else:
        verb = "tăng tiếp lên" if ev["kind"] == "ESCALATE" else "lên"
        lv = ev["level"]
        body = f"{where} {verb} mức {lv} ({names.get(lv, lv)}) lúc {t} giờ VN, trước đó {prev}."
    return f"{prefix} LEWS: {body}{scen} Xem dashboard. {NOT_OFFICIAL_VI}"


def sms_text(ev: dict, prefix: str = "[THU NGHIEM]", offset_h: float = 7) -> str:
    """ASCII text of one event, at most SMS_MAX GSM-7 units (long ids are cut, never the closing sentence)."""
    t = local_time(ev["timestamp"], offset_h).strftime("%d/%m/%y %H:%M")
    what = "NODE_DEGRADED" if ev["kind"] == "DEGRADED" else ("len tiep " if ev["kind"] == "ESCALATE" else "len ") + ev["level"]
    where = " ".join(x for x in (ev.get("scenario"), "nut " + str(ev["node_id"]), ev.get("site_id")) if x)
    tail = f" {what} {t} gio VN. {NOT_OFFICIAL_SMS}"
    head = strip_diacritics(f"{prefix} LEWS {where}")
    tail = strip_diacritics(tail)
    room = SMS_MAX - gsm7_length(tail)
    while gsm7_length(head) > room:
        head = head[:-1]
    return head + tail


def test_text(channel: str, prefix: str = "[THU NGHIEM]") -> str:
    """One-off message to check that a channel and its credentials work."""
    text = f"{prefix} LEWS: tin kiem tra kenh {channel}. Khong phai canh bao."
    return text if channel == "sms" else f"{prefix} LEWS: tin kiểm tra kênh {channel}. Không phải cảnh báo."
