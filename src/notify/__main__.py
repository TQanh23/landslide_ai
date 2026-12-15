"""CLI of m16_10 (run from the repo root): python -m src.notify {replay,test,zalo-chat-id} ...

  replay        read one scenario x QC x rule (x node) of the m16_1 pack, build the alert events, send or dry-run them
  test          send one check message per recipient of a channel
  zalo-chat-id  list the chat ids of the people who wrote to the Zalo bot (put yours in ZALO_CHAT_IDS)
Real sending needs both LEWS_NOTIFY_SEND=1 (in .env or the environment) and --send; otherwise everything is a dry-run.
"""
import argparse
import sys

import pandas as pd

from src.notify import events as evm
from src.notify import notifier as nt

QC_DEFAULT = "CALIBRATED_THIRD_PARTY_M12_30"
RULE_DEFAULT = "wsr"


def pack_levels(scenario: str, qc: str, rule: str, nodes=None, site=None) -> pd.DataFrame:
    """scenario, node_id, site_id, timestamp, level rows of the m16_1 pack (SHA256-checked by src.dashboard.data)."""
    from src.dashboard import data
    nodes = nodes or data.options()[scenario]["nodes"]
    parts = [data.timeline(scenario, qc, rule, n) for n in nodes]
    tl = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    if tl.empty:
        raise SystemExit(f"no rows for {scenario} / {qc} / {rule} / {nodes}")
    tl = tl[tl["site_id"].notna()]
    if site:
        tl = tl[tl["site_id"] == site]
    return tl[["scenario", "node_id", "site_id", "timestamp", "level"]].reset_index(drop=True)


def _notifier(args, cfg, env):
    channel = nt.build_channel(args.channel, env, cfg)
    send = nt.send_enabled(args.send, env)
    if args.send and not send:
        print(f"--send given but {nt.SEND_ENV} is not 1: dry-run only.", file=sys.stderr)
    if send and not channel.recipients:
        raise SystemExit("no recipient: set ZALO_CHAT_IDS or SMSGW_PHONES in .env")
    return nt.Notifier(channel, log_path=nt.REPO / cfg["send_log"], send=send,
                       max_messages=cfg["max_messages_per_run"], prefix=cfg["prefix"],
                       offset_h=cfg["timezone_offset_h"])


def _summary(records):
    s = pd.Series([r["status"] for r in records]).value_counts().to_dict() if records else {}
    print("status:", s or "no message")
    for r in records:
        if r["status"] == "FAILED":
            print(f"  FAILED {r['recipient']}: {r['detail']}", file=sys.stderr)


def main(argv=None):
    cfg = nt.load_config()
    p = argparse.ArgumentParser(prog="python -m src.notify", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay")
    r.add_argument("--scenario", default="MCC_S1", choices=["MCC_S1", "TT_2017"])
    r.add_argument("--qc", default=QC_DEFAULT)
    r.add_argument("--rule", default=RULE_DEFAULT)
    r.add_argument("--node", action="append", help="node id (repeat); default all nodes of the scenario")
    r.add_argument("--site", help="site id, e.g. SITE_HIGH; default every site")
    r.add_argument("--limit", type=int, default=None, help="only the first N NOTIFY events")
    t = sub.add_parser("test")
    for q in (r, t):
        q.add_argument("--channel", default=cfg["default_channel"], choices=["dry_run", "zalo", "sms"])
        q.add_argument("--send", action="store_true", help="really send (also needs LEWS_NOTIFY_SEND=1)")
    sub.add_parser("zalo-chat-id")
    args = p.parse_args(argv)
    env = nt.load_env()

    if args.cmd == "zalo-chat-id":
        z = nt.build_channel("zalo", {**env, "ZALO_CHAT_IDS": env.get("ZALO_CHAT_IDS", "")}, cfg)
        rows = z.chat_ids()
        if not rows:
            print("No message found. Open the bot in Zalo, send it any text, then run this again.")
        for cid, who, text in rows:
            print(f"chat_id={cid}  name={who!r}  text={text!r}")
        return 0

    n = _notifier(args, cfg, env)
    if args.cmd == "test":
        _summary(n.send_test())
        return 0

    lv = pack_levels(args.scenario, args.qc, args.rule, args.node, args.site)
    ev = evm.alert_events(lv, cfg["min_level"], cfg["cooldown_h"], cfg["notify_degraded"])
    todo = ev[ev["decision"] == "NOTIFY"]
    if args.limit is not None:
        todo = todo.head(args.limit)
    print(f"{args.scenario} {args.qc} {args.rule}: {len(ev)} events, {int((ev['decision'] == 'NOTIFY').sum())} to "
          f"notify, {int((ev['decision'] == 'COOLDOWN').sum())} held by the {cfg['cooldown_h']} h cooldown; "
          f"mode {n.mode}, channel {n.channel_name}")
    _summary(n.dispatch(todo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
