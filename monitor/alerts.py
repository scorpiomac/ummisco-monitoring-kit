from __future__ import annotations

import logging
import os
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Iterable
import requests

log = logging.getLogger("ummisco.alerts")


@dataclass
class Alert:
    level: str  # critical | warning | info
    kind: str
    title: str
    body: str
    url: str = ""

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.url}:{self.title}"


LEVEL_RANK = {"info": 10, "warning": 20, "critical": 30}


class AlertDispatcher:
    def __init__(self, cfg: dict) -> None:
        self.cfg = cfg.get("alerts", {})
        self.min_level = LEVEL_RANK.get(self.cfg.get("min_level", "warning"), 20)

    def should_send(self, alert: Alert) -> bool:
        return LEVEL_RANK.get(alert.level, 0) >= self.min_level

    def dispatch(self, alerts: Iterable[Alert], site_name: str) -> None:
        alerts = [a for a in alerts if self.should_send(a)]
        if not alerts:
            return
        text = self._format(alerts, site_name)
        subject = (
            f"{self.cfg.get('email', {}).get('subject_prefix', '[MONITOR]')} "
            f"{site_name}: {len(alerts)} alerte(s)"
        )
        if self.cfg.get("email", {}).get("enabled"):
            self._email(subject, text)
        if self.cfg.get("free_mobile", {}).get("enabled"):
            self._free_mobile(f"{site_name}: {alerts[0].title}"[:160])
        if self.cfg.get("twilio", {}).get("enabled"):
            self._twilio(f"{site_name}: {alerts[0].title}"[:160])
        if self.cfg.get("webhook", {}).get("enabled"):
            self._webhook(subject, text)

    def send_digest(self, site_name: str, summary: str) -> None:
        if not self.cfg.get("daily_digest"):
            return
        subject = (
            f"{self.cfg.get('email', {}).get('subject_prefix', '[MONITOR]')} "
            f"{site_name}: digest quotidien OK"
        )
        if self.cfg.get("email", {}).get("enabled"):
            self._email(subject, summary)

    @staticmethod
    def _format(alerts: list[Alert], site_name: str) -> str:
        lines = [f"Site: {site_name}", ""]
        for a in alerts:
            lines.append(f"[{a.level.upper()}] {a.kind} — {a.title}")
            if a.url:
                lines.append(f"URL: {a.url}")
            lines.append(a.body)
            lines.append("-" * 40)
        return "\n".join(lines)

    def _email(self, subject: str, body: str) -> None:
        host = os.environ.get("SMTP_HOST", "")
        port = int(os.environ.get("SMTP_PORT", "587"))
        user = os.environ.get("SMTP_USER", "")
        password = os.environ.get("SMTP_PASS", "")
        mail_from = os.environ.get("SMTP_FROM", user)
        mail_to = [
            x.strip()
            for x in os.environ.get("ALERT_TO", "").split(",")
            if x.strip()
        ]
        if not host or not mail_to:
            log.error("SMTP non configuré (SMTP_HOST / ALERT_TO)")
            return
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = mail_from
        msg["To"] = ", ".join(mail_to)
        msg.set_content(body)
        use_tls = os.environ.get("SMTP_TLS", "1") == "1"
        try:
            if use_tls:
                with smtplib.SMTP(host, port, timeout=30) as smtp:
                    smtp.ehlo()
                    smtp.starttls(context=ssl.create_default_context())
                    if user:
                        smtp.login(user, password)
                    smtp.send_message(msg)
            else:
                with smtplib.SMTP_SSL(host, port, timeout=30) as smtp:
                    if user:
                        smtp.login(user, password)
                    smtp.send_message(msg)
            log.info("Email envoyé à %s", mail_to)
        except Exception:
            log.exception("Échec envoi email")

    def _free_mobile(self, text: str) -> None:
        user = os.environ.get("FREE_MOBILE_USER", "")
        password = os.environ.get("FREE_MOBILE_PASS", "")
        if not user or not password:
            log.error("Free Mobile non configuré")
            return
        try:
            r = requests.get(
                "https://smsapi.free-mobile.fr/sendmsg",
                params={"user": user, "pass": password, "msg": text},
                timeout=20,
            )
            r.raise_for_status()
            log.info("SMS Free Mobile envoyé")
        except Exception:
            log.exception("Échec SMS Free Mobile")

    def _twilio(self, text: str) -> None:
        sid = os.environ.get("TWILIO_ACCOUNT_SID", "")
        token = os.environ.get("TWILIO_AUTH_TOKEN", "")
        from_n = os.environ.get("TWILIO_FROM", "")
        to_n = os.environ.get("TWILIO_TO", "")
        if not all([sid, token, from_n, to_n]):
            log.error("Twilio non configuré")
            return
        try:
            r = requests.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                data={"From": from_n, "To": to_n, "Body": text},
                auth=(sid, token),
                timeout=20,
            )
            r.raise_for_status()
            log.info("SMS Twilio envoyé")
        except Exception:
            log.exception("Échec SMS Twilio")

    def _webhook(self, subject: str, body: str) -> None:
        url = os.environ.get("WEBHOOK_URL", "")
        if not url:
            log.error("WEBHOOK_URL manquant")
            return
        payload = {"text": f"{subject}\n\n{body}", "content": f"{subject}\n\n{body}"}
        try:
            r = requests.post(url, json=payload, timeout=20)
            r.raise_for_status()
            log.info("Webhook notifié")
        except Exception:
            log.exception("Échec webhook")
