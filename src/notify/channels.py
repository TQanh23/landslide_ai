"""Delivery channels of the m16_10 test notifications (artifacts/decisions/m16_10_plan.md section 1).

DryRunChannel   prints the text; the default, used by every test; never opens a connection.
ZaloBotChannel  Zalo Bot Platform (https://docs.zaloplatforms.com/zalo-bot): POST
                https://bot-api.zaloplatforms.com/bot<TOKEN>/sendMessage {chat_id, text}; getUpdates lists the chats
                that wrote to the bot (a recipient has to message the bot once before it can be reached).
AndroidSmsGatewayChannel  SMS Gateway for Android (capcom6, open source): an Android phone with a SIM sends the SMS;
                POST <base>/3rdparty/v1/messages {textMessage: {text}, phoneNumbers: [...]}, HTTP Basic auth; base is
                the phone's local server (http://<phone-ip>:8080) or the cloud relay https://api.sms-gate.app.
Only the standard library (urllib). Secrets never appear in a result, a log line or an exception text.
"""
import base64
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field

ZALO_API = "https://bot-api.zaloplatforms.com"
TIMEOUT_S = 15


@dataclass
class SendResult:
    ok: bool
    status: str            # DRY_RUN | SENT | FAILED
    detail: str = ""
    provider_id: str = ""


def mask(recipient) -> str:
    """Recipient shown in logs: the last 4 characters only."""
    s = str(recipient)
    return "***" + s[-4:] if len(s) > 4 else "***"


def urllib_opener(req: urllib.request.Request, timeout: float = TIMEOUT_S):
    """(HTTP status, body bytes); HTTP errors are returned, not raised. Network errors raise OSError."""
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class _Redactor:
    def __init__(self, *secrets):
        self.secrets = [s for s in secrets if s]

    def __call__(self, text) -> str:
        text = str(text)
        for s in self.secrets:
            text = text.replace(s, "***")
        return text


class DryRunChannel:
    name = "dry_run"
    real = False

    def __init__(self, recipients=("operator",), echo=True):
        self.recipients = list(recipients)
        self.echo = echo
        self.outbox = []

    def send(self, text: str, recipient) -> SendResult:
        self.outbox.append((recipient, text))
        if self.echo:
            print(f"[dry-run -> {mask(recipient)}] {text}")
        return SendResult(True, "DRY_RUN")


class ZaloBotChannel:
    name = "zalo"
    real = True
    text_kind = "zalo"

    def __init__(self, token: str, chat_ids, opener=urllib_opener, api: str = ZALO_API):
        if not token:
            raise ValueError("ZALO_BOT_TOKEN is empty (put it in .env)")
        self._token = token
        self.recipients = [c for c in chat_ids if c]
        self.opener = opener
        self.api = api.rstrip("/")
        self._redact = _Redactor(token)

    def _call(self, method: str, payload: dict):
        req = urllib.request.Request(f"{self.api}/bot{self._token}/{method}", method="POST",
                                     data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            status, body = self.opener(req, timeout=TIMEOUT_S)
        except OSError as e:
            return None, self._redact(f"network error: {e}")
        try:
            data = json.loads(body.decode("utf-8") or "{}")
        except ValueError:
            return None, self._redact(f"HTTP {status}, body is not JSON")
        if status >= 400 or not data.get("ok", False):
            desc = data.get("description") or data.get("message") or data.get("error_code") or ""
            return None, self._redact(f"HTTP {status} {desc}".strip())
        return data, ""

    def send(self, text: str, recipient) -> SendResult:
        data, err = self._call("sendMessage", {"chat_id": str(recipient), "text": text[:2000]})
        if data is None:
            return SendResult(False, "FAILED", err)
        mid = (data.get("result") or {}).get("message_id", "")
        return SendResult(True, "SENT", "", str(mid))

    def chat_ids(self, timeout_s: int = 0) -> list:
        """[(chat_id, display name, last text)] of the chats in getUpdates; ValueError with the reason on failure."""
        data, err = self._call("getUpdates", {"timeout": str(timeout_s)})
        if data is None:
            raise ValueError(err)
        res = data.get("result") or []
        res = res if isinstance(res, list) else [res]
        out = []
        for upd in res:
            msg = (upd or {}).get("message") or {}
            chat = msg.get("chat") or {}
            if chat.get("id"):
                who = (msg.get("from") or {}).get("display_name", "")
                out.append((str(chat["id"]), who, msg.get("text", "")))
        return out


class AndroidSmsGatewayChannel:
    name = "sms"
    real = True
    text_kind = "sms"

    def __init__(self, base_url: str, username: str, password: str, phones, path: str = "/3rdparty/v1/messages",
                 opener=urllib_opener):
        if not (base_url and username and password):
            raise ValueError("SMSGW_URL, SMSGW_USERNAME and SMSGW_PASSWORD must be set (put them in .env)")
        self.url = base_url.rstrip("/") + "/" + path.lstrip("/")
        self._auth = "Basic " + base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        self.recipients = [p for p in phones if p]
        self.opener = opener
        self._redact = _Redactor(password, self._auth)

    def send(self, text: str, recipient) -> SendResult:
        body = {"textMessage": {"text": text}, "phoneNumbers": [str(recipient)]}
        req = urllib.request.Request(self.url, method="POST", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json", "Authorization": self._auth})
        try:
            status, raw = self.opener(req, timeout=TIMEOUT_S)
        except OSError as e:
            return SendResult(False, "FAILED", self._redact(f"network error: {e}"))
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            data = {}
        if status >= 400:
            return SendResult(False, "FAILED", self._redact(f"HTTP {status} {data.get('message', '')}".strip()))
        state = data.get("state") or data.get("status") or ""
        return SendResult(True, "SENT", f"gateway state {state}".strip(), str(data.get("id", "")))
