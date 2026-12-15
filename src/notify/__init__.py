"""m16_10: test notifications to the operator (Zalo Bot, SMS Gateway for Android, dry-run) when a fused level rises.

events.alert_events() decides, notifier.Notifier sends and logs, channels.* deliver, message.* write the text.
Reads levels already computed by fuse() / the m16_1 pack; computes no detector, threshold or level. Dry-run unless
LEWS_NOTIFY_SEND=1 and --send are both given. Experimental prototype on simulated data: not a warning service.
"""
