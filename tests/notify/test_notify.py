"""m16_10 G1 (artifacts/decisions/m16_10_plan.md section 2): events, text, channels, two-key send, cap, duplicates.

No network: HTTP channels get a fake opener; the default path never builds a real channel.
"""
import base64
import json

import pandas as pd
import pytest

from src.notify import channels as ch
from src.notify import events as evm
from src.notify import message as msg
from src.notify import notifier as nt

T0 = pd.Timestamp("2017-08-01 00:00", tz="UTC")


def series(levels, node="N1", site="SITE_HIGH", scenario="SC", step_min=10, start=T0):
    return pd.DataFrame({"scenario": scenario, "node_id": node, "site_id": site,
                         "timestamp": [start + pd.Timedelta(minutes=step_min * i) for i in range(len(levels))],
                         "level": levels})


def notify(ev):
    return ev[ev["decision"] == "NOTIFY"]


# ---------------- events ----------------

def test_raise_on_crossing_up_only():
    ev = evm.alert_events(series(["WATCH", "WARNING", "WARNING", "WATCH", "NORMAL"]), cooldown_h=0)
    assert list(ev["kind"]) == ["RAISE"] and ev["prev_level"].iloc[0] == "WATCH"
    assert ev["timestamp"].iloc[0] == T0 + pd.Timedelta(minutes=10)


def test_cooldown_holds_a_second_raise_then_releases():
    lv = ["WATCH", "WARNING", "WATCH", "WARNING"]          # second RAISE 20 min after the first
    ev = evm.alert_events(series(lv), cooldown_h=6)
    assert list(ev["decision"]) == ["NOTIFY", "COOLDOWN"]
    lv2 = series(["WATCH", "WARNING", "WATCH", "WARNING"], step_min=4 * 60)  # 8 h apart
    assert list(evm.alert_events(lv2, cooldown_h=6)["decision"]) == ["NOTIFY", "NOTIFY"]


def test_cooldown_zero_equals_raw_upward_crossings():
    lv = ["NORMAL", "WARNING", "WATCH", "DANGER", "NODE_DEGRADED", "WARNING", "WARNING", "ADVISORY", "WARNING"]
    s = series(lv)
    r = s["level"].map(evm.rank)
    raw = int(((r >= 3) & ~(r.shift(fill_value=-1) >= 3)).sum())
    ev = evm.alert_events(s, cooldown_h=0)
    assert int((ev["kind"] == "RAISE").sum()) == raw == 4


def test_escalate_ignores_cooldown():
    ev = evm.alert_events(series(["WATCH", "WARNING", "DANGER"]), cooldown_h=6)
    assert list(ev["kind"]) == ["RAISE", "ESCALATE"] and set(ev["decision"]) == {"NOTIFY"}


def test_raise_to_higher_level_within_cooldown_is_sent():
    ev = evm.alert_events(series(["WATCH", "WARNING", "WATCH", "DANGER"]), cooldown_h=6)
    assert list(ev["decision"]) == ["NOTIFY", "NOTIFY"] and ev["level"].iloc[1] == "DANGER"


def test_non_ordered_states_never_raise_and_degraded_off_by_default():
    ev = evm.alert_events(series(["NORMAL", "NODE_DEGRADED", "SPATIAL_UNKNOWN", None, "WATCH"]), cooldown_h=0)
    assert ev.empty


def test_degraded_when_enabled_with_its_own_cooldown():
    s = series(["NORMAL", "NODE_DEGRADED", "NORMAL", "NODE_DEGRADED"])
    ev = evm.alert_events(s, cooldown_h=6, notify_degraded=True)
    assert list(ev["kind"]) == ["DEGRADED", "DEGRADED"] and list(ev["decision"]) == ["NOTIFY", "COOLDOWN"]


def test_series_are_independent_per_node_and_site():
    s = pd.concat([series(["WATCH", "WARNING"], site="SITE_HIGH"), series(["WATCH", "WARNING"], site="SITE_LOW"),
                   series(["WATCH", "WARNING"], node="N2")])
    ev = evm.alert_events(s.sample(frac=1, random_state=0), cooldown_h=6)  # order of rows does not matter
    assert len(notify(ev)) == 3 and ev["event_id"].is_unique


def test_event_id_stable_and_bad_inputs():
    a = evm.alert_events(series(["WATCH", "WARNING"]))["event_id"].iloc[0]
    assert a == evm.alert_events(series(["WATCH", "WARNING"]))["event_id"].iloc[0]
    with pytest.raises(ValueError):
        evm.alert_events(series(["WATCH"]), min_level="NODE_DEGRADED")
    with pytest.raises(ValueError):
        evm.alert_events(series(["WATCH"]).drop(columns="level"))


def test_min_level_danger():
    ev = evm.alert_events(series(["WATCH", "WARNING", "DANGER", "WARNING"]), min_level="DANGER")
    assert list(ev["kind"]) == ["RAISE"] and ev["level"].iloc[0] == "DANGER"


# ---------------- text ----------------

EV = {"scenario": "MCC_S1", "node_id": "S1_9975", "site_id": "SITE_HIGH", "timestamp": T0, "level": "WARNING",
      "prev_level": "WATCH", "kind": "RAISE", "event_id": "x"}


@pytest.mark.parametrize("kind,level", [("RAISE", "WARNING"), ("ESCALATE", "DANGER"), ("DEGRADED", "NODE_DEGRADED")])
def test_sms_text_one_gsm7_segment_and_disclaimer(kind, level):
    ev = {**EV, "kind": kind, "level": level, "node_id": "A_VERY_LONG_NODE_IDENTIFIER_" * 4}
    t = msg.sms_text(ev)
    assert t.isascii() and msg.gsm7_length(t) is not None and msg.gsm7_length(t) <= msg.SMS_MAX
    assert t.endswith(msg.NOT_OFFICIAL_SMS) and "THU NGHIEM" in t


def test_zalo_text_vietnam_time_and_disclaimer():
    t = msg.zalo_text(EV)
    assert "01/08/2017 07:00 giờ VN" in t and "Nguy cơ cao" in t and t.endswith(msg.NOT_OFFICIAL_VI)
    assert t.startswith("[THU NGHIEM]")


def test_strip_diacritics_and_gsm_ext():
    assert msg.strip_diacritics("Dữ liệu mô phỏng, Đà") == "Du lieu mo phong, Da"
    assert msg.gsm7_length("[a]") == 5 and msg.gsm7_length("ữ") is None


# ---------------- channels ----------------

class FakeOpener:
    def __init__(self, status=200, body=None, exc=None):
        self.status, self.body, self.exc, self.calls = status, body, exc, []

    def __call__(self, req, timeout=None):
        self.calls.append(req)
        if self.exc:
            raise self.exc
        return self.status, json.dumps(self.body if self.body is not None else {}).encode()


TOKEN = "123456:secret-token-value"


def test_zalo_send_request_and_result():
    op = FakeOpener(body={"ok": True, "result": {"message_id": "m1", "date": 1}})
    z = ch.ZaloBotChannel(TOKEN, ["chat9"], opener=op)
    r = z.send("hello", "chat9")
    req = op.calls[0]
    assert req.full_url == f"https://bot-api.zaloplatforms.com/bot{TOKEN}/sendMessage" and req.get_method() == "POST"
    assert json.loads(req.data) == {"chat_id": "chat9", "text": "hello"}
    assert (r.ok, r.status, r.provider_id) == (True, "SENT", "m1")


@pytest.mark.parametrize("op", [FakeOpener(status=401, body={"ok": False, "description": f"bad {TOKEN}"}),
                                FakeOpener(exc=OSError(f"cannot reach /bot{TOKEN}/sendMessage"))])
def test_zalo_failure_never_leaks_token(op):
    r = ch.ZaloBotChannel(TOKEN, ["c"], opener=op).send("x", "c")
    assert r.status == "FAILED" and TOKEN not in r.detail and "***" in r.detail


def test_zalo_chat_ids_from_get_updates():
    body = {"ok": True, "result": [{"message": {"chat": {"id": "c42", "chat_type": "PRIVATE"},
                                                "from": {"display_name": "Quynh"}, "text": "hi"}}]}
    assert ch.ZaloBotChannel(TOKEN, [], opener=FakeOpener(body=body)).chat_ids() == [("c42", "Quynh", "hi")]
    single = {"ok": True, "result": body["result"][0]}
    assert ch.ZaloBotChannel(TOKEN, [], opener=FakeOpener(body=single)).chat_ids()[0][0] == "c42"


def test_sms_gateway_request_and_failure():
    op = FakeOpener(status=202, body={"id": "abc", "state": "Pending"})
    s = ch.AndroidSmsGatewayChannel("http://192.168.1.5:8080/", "sms", "pw-SECRET", ["+84901234567"], opener=op)
    r = s.send("hi", "+84901234567")
    req = op.calls[0]
    assert req.full_url == "http://192.168.1.5:8080/3rdparty/v1/messages"
    assert json.loads(req.data) == {"textMessage": {"text": "hi"}, "phoneNumbers": ["+84901234567"]}
    assert req.get_header("Authorization") == "Basic " + base64.b64encode(b"sms:pw-SECRET").decode()
    assert (r.status, r.provider_id) == ("SENT", "abc")
    bad = ch.AndroidSmsGatewayChannel("http://h", "sms", "pw-SECRET", ["1"],
                                      opener=FakeOpener(exc=OSError("auth pw-SECRET refused"))).send("x", "1")
    assert bad.status == "FAILED" and "pw-SECRET" not in bad.detail


def test_channels_refuse_missing_credentials():
    with pytest.raises(ValueError):
        ch.ZaloBotChannel("", ["c"])
    with pytest.raises(ValueError):
        ch.AndroidSmsGatewayChannel("http://h", "", "", ["1"])


# ---------------- notifier ----------------

def events_df(n=3):
    s = pd.concat([series(["WATCH", "WARNING"], node=f"N{i}") for i in range(n)])
    return evm.alert_events(s)


def zalo(op):
    return ch.ZaloBotChannel(TOKEN, ["chatA", "chatB"], opener=op)


@pytest.mark.parametrize("flag,envval,expect", [(False, "1", False), (True, "0", False), (True, "", False),
                                                (True, "1", True)])
def test_two_keys(flag, envval, expect):
    assert nt.send_enabled(flag, {nt.SEND_ENV: envval}) is expect


def test_default_is_dry_run_and_opens_no_connection(tmp_path):
    op = FakeOpener(body={"ok": True, "result": {}})
    n = nt.Notifier(zalo(op), log_path=tmp_path / "log.jsonl", send=False, echo=False)
    recs = n.dispatch(events_df())
    assert op.calls == [] and {r["status"] for r in recs} == {"DRY_RUN"} and len(recs) == 6
    assert n.channel_name == "zalo" and n.mode == "dry_run"


def test_send_cap_and_no_duplicate_on_rerun(tmp_path):
    op = FakeOpener(body={"ok": True, "result": {"message_id": "m"}})
    log = tmp_path / "log.jsonl"
    recs = nt.Notifier(zalo(op), log_path=log, send=True, max_messages=4, echo=False).dispatch(events_df(3))
    st = [r["status"] for r in recs]
    assert st.count("SENT") == 4 and st.count("SKIPPED_CAP") == 2 and len(op.calls) == 4
    recs2 = nt.Notifier(zalo(op), log_path=log, send=True, max_messages=20, echo=False).dispatch(events_df(3))
    st2 = [r["status"] for r in recs2]
    assert st2.count("SKIPPED_DUPLICATE") == 4 and st2.count("SENT") == 2 and len(op.calls) == 6


def test_log_has_no_secret_and_masks_recipient(tmp_path):
    log = tmp_path / "log.jsonl"
    op = FakeOpener(status=500, body={"ok": False, "description": TOKEN})
    nt.Notifier(zalo(op), log_path=log, send=True, echo=False).dispatch(events_df(1))
    text = log.read_text(encoding="utf-8")
    assert TOKEN not in text and "chatA" not in text and "***hatA" in text and '"FAILED"' in text


def test_cooldown_rows_are_not_sent(tmp_path):
    ev = evm.alert_events(series(["WATCH", "WARNING", "WATCH", "WARNING"]), cooldown_h=6)
    recs = nt.Notifier(ch.DryRunChannel(echo=False), log_path=None).dispatch(ev)
    assert len(recs) == 1


def test_build_channel_from_env_and_config_defaults():
    cfg = nt.load_config()
    assert cfg["default_channel"] == "dry_run" and cfg["min_level"] == "WARNING" and cfg["notify_degraded"] is False
    env = {"SMSGW_URL": "http://h:8080", "SMSGW_USERNAME": "sms", "SMSGW_PASSWORD": "p", "SMSGW_PHONES": "+841, +842"}
    s = nt.build_channel("sms", env, cfg)
    assert s.recipients == ["+841", "+842"] and s.url.endswith(cfg["sms_gateway_path"])
    assert nt.build_channel("dry_run", {}, cfg).real is False
    with pytest.raises(ValueError):
        nt.build_channel("telegram", {}, cfg)


def test_load_env_file_does_not_override_environment(tmp_path):
    f = tmp_path / ".env"
    f.write_text("A=from_file\nB='quoted'\n# C=x\n", encoding="utf-8")
    env = nt.load_env(f, environ={"A": "from_env"})
    assert env == {"A": "from_env", "B": "quoted"}


def test_send_test_message(tmp_path):
    op = FakeOpener(body={"ok": True, "result": {"message_id": "t"}})
    recs = nt.Notifier(zalo(op), log_path=tmp_path / "l.jsonl", send=True, echo=False).send_test()
    assert [r["status"] for r in recs] == ["SENT", "SENT"] and "Không phải cảnh báo" in recs[0]["text"]
