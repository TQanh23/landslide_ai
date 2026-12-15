"""Send m16_10 alert events through a channel and keep a JSONL send log (artifacts/decisions/m16_10_plan.md).

Two keys for a real send: the environment variable LEWS_NOTIFY_SEND=1 and the --send flag (send_enabled() below).
Without both, a real channel is replaced by DryRunChannel with the same recipients and the same text: nothing leaves
the machine. Real sends are capped per run; an event already SENT to a recipient on a channel is not sent again.
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

from src.notify import channels as ch
from src.notify import message as msg

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO / "config" / "notify_config.yaml"
SEND_ENV = "LEWS_NOTIFY_SEND"


def load_config(path=CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))["notify"]


def load_env(path=REPO / ".env", environ=None) -> dict:
    """os.environ plus the KEY=VALUE lines of .env that are not already set (no extra dependency)."""
    env = dict(os.environ if environ is None else environ)
    p = Path(path)
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            env.setdefault(k, v)
    return env


def send_enabled(flag: bool, env: dict) -> bool:
    """True only with both keys: the --send flag and LEWS_NOTIFY_SEND=1."""
    return bool(flag) and str(env.get(SEND_ENV, "")).strip() == "1"


def _split(v) -> list:
    return [x.strip() for x in str(v or "").split(",") if x.strip()]


def build_channel(name: str, env: dict, cfg: dict = None, opener=None):
    """dry_run | zalo | sms from the credentials in env (ValueError naming the missing keys, never their values)."""
    cfg = cfg or load_config()
    kw = {"opener": opener} if opener else {}
    if name == "dry_run":
        return ch.DryRunChannel()
    if name == "zalo":
        return ch.ZaloBotChannel(env.get("ZALO_BOT_TOKEN", ""), _split(env.get("ZALO_CHAT_IDS")), **kw)
    if name == "sms":
        return ch.AndroidSmsGatewayChannel(env.get("SMSGW_URL", ""), env.get("SMSGW_USERNAME", ""),
                                           env.get("SMSGW_PASSWORD", ""), _split(env.get("SMSGW_PHONES")),
                                           path=cfg.get("sms_gateway_path", "/3rdparty/v1/messages"), **kw)
    raise ValueError(f"unknown channel {name!r} (dry_run, zalo, sms)")


def _key(recipient) -> str:
    return hashlib.sha256(str(recipient).encode("utf-8")).hexdigest()[:12]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Notifier:
    def __init__(self, channel, log_path=None, send=False, max_messages=20, prefix="[THU NGHIEM]", offset_h=7,
                 echo=True):
        self.target = channel
        self.send = bool(send) and getattr(channel, "real", False)
        recipients = getattr(channel, "recipients", None) or ["operator"]
        self.channel = channel if self.send else ch.DryRunChannel(recipients, echo=echo)
        self.channel_name = getattr(channel, "name", "dry_run")
        self.text_kind = getattr(channel, "text_kind", "zalo")
        self.log_path = Path(log_path) if log_path else None
        self.max_messages = int(max_messages)
        self.prefix, self.offset_h = prefix, offset_h
        self.attempts = 0
        self._names = msg.level_names()

    @property
    def mode(self) -> str:
        return "send" if self.send else "dry_run"

    def _sent_before(self) -> set:
        done = set()
        if self.log_path and self.log_path.exists():
            for line in self.log_path.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("status") == "SENT":
                    done.add((r.get("event_id"), r.get("channel"), r.get("recipient_key")))
        return done

    def text(self, ev: dict) -> str:
        if self.text_kind == "sms":
            return msg.sms_text(ev, self.prefix, self.offset_h)
        return msg.zalo_text(ev, self.prefix, self.offset_h, self._names)

    def _write(self, records):
        if not self.log_path or not records:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a", encoding="utf-8", newline="\n") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def _deliver(self, ev: dict, text: str, done: set) -> list:
        out = []
        for rcp in self.channel.recipients:
            rec = {"logged_at": _now(), "event_id": ev.get("event_id", ""), "scenario": ev.get("scenario"),
                   "node_id": ev.get("node_id"), "site_id": ev.get("site_id"),
                   "timestamp": pd.Timestamp(ev["timestamp"]).isoformat() if ev.get("timestamp") is not None else None,
                   "level": ev.get("level"), "kind": ev.get("kind"), "channel": self.channel_name, "mode": self.mode,
                   "recipient": ch.mask(rcp), "recipient_key": _key(rcp), "text": text}
            if self.send and (rec["event_id"], self.channel_name, rec["recipient_key"]) in done:
                rec.update(status="SKIPPED_DUPLICATE", detail="", provider_id="")
            elif self.send and self.attempts >= self.max_messages:
                rec.update(status="SKIPPED_CAP", detail=f"max_messages_per_run = {self.max_messages}", provider_id="")
            else:
                if self.send:
                    self.attempts += 1
                res = self.channel.send(text, rcp)
                rec.update(status=res.status, detail=res.detail, provider_id=res.provider_id)
            out.append(rec)
        return out

    def dispatch(self, events: pd.DataFrame) -> list:
        """Deliver the NOTIFY rows of events.alert_events(); returns (and appends to the log) one record per send."""
        done = self._sent_before()
        records = []
        if events is not None and len(events):
            for ev in events[events["decision"] == "NOTIFY"].to_dict("records"):
                records += self._deliver(ev, self.text(ev), done)
        self._write(records)
        return records

    def send_test(self) -> list:
        """One check message per recipient (kind TEST), to verify the channel and its credentials."""
        text = msg.test_text(self.channel_name, self.prefix)
        ev = {"event_id": "TEST-" + _now(), "kind": "TEST", "timestamp": None}
        records = self._deliver(ev, text, set())
        self._write(records)
        return records
