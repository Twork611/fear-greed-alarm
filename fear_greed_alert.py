#!/usr/bin/env python3
"""Fear & Greed Alarm.

Schickt eine E-Mail, wenn der CNN Fear & Greed Index unter LOW fällt
oder über HIGH steigt. Es wird nur beim Eintritt in die Zone alarmiert,
nicht jeden Tag, solange der Index dort bleibt.

Zugangsdaten kommen aus Umgebungsvariablen:
  SMTP_HOST, SMTP_PORT (465 oder 587), SMTP_USER, SMTP_PASSWORD, MAIL_TO (optional)

Test der Mail-Einrichtung:  python fear_greed_alert.py --test-mail
"""
import json
import os
import smtplib
import ssl
import sys
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

LOW = 25    # darunter: Extreme Angst
HIGH = 75   # darüber: Extreme Gier
URL = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"
PAGE = "https://edition.cnn.com/markets/fear-and-greed"
STATE_FILE = Path(__file__).with_name("state.json")


def fetch_index():
    req = urllib.request.Request(
        URL,
        headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    fg = data["fear_and_greed"]
    return float(fg["score"]), str(fg.get("rating", ""))


def zone(score):
    if score < LOW:
        return "extreme_fear"
    if score > HIGH:
        return "extreme_greed"
    return "neutral"


def send_mail(subject, body):
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT", "465"))
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASSWORD"]
    to = os.environ.get("MAIL_TO") or user

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = to
    msg.set_content(body)

    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=30) as s:
            s.login(user, password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as s:
            s.starttls(context=ctx)
            s.login(user, password)
            s.send_message(msg)


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2))


def main():
    if "--test-mail" in sys.argv:
        send_mail("Fear & Greed Alarm: Testmail", "Die E-Mail-Einrichtung funktioniert.")
        print("Testmail gesendet.")
        return

    state = load_state()

    try:
        score, rating = fetch_index()
    except Exception as exc:  # Datenquelle ist inoffiziell und kann sich ändern
        print(f"Abruf fehlgeschlagen: {exc}")
        if not state.get("error_notified"):
            send_mail(
                "Fear & Greed Alarm: Datenabruf fehlgeschlagen",
                f"Der Index konnte nicht abgerufen werden:\n{exc}\n\n"
                "Möglicherweise hat CNN die Schnittstelle geändert. "
                "Du bekommst diese Warnung nur einmal.",
            )
            state["error_notified"] = True
            save_state(state)
        return

    state["error_notified"] = False
    old = state.get("zone", "neutral")
    new = zone(score)

    if new != old and new != "neutral":
        if new == "extreme_fear":
            title = f"Fear & Greed: Extreme Angst ({score:.0f})"
            text = f"Der Index ist auf {score:.1f} gefallen (Schwelle: unter {LOW})."
        else:
            title = f"Fear & Greed: Extreme Gier ({score:.0f})"
            text = f"Der Index ist auf {score:.1f} gestiegen (Schwelle: über {HIGH})."
        send_mail(title, f"{text}\nEinstufung bei CNN: {rating}\n\nDetails: {PAGE}")
        print(f"Alarm gesendet: {title}")
    else:
        print(f"Kein Alarm. Index: {score:.1f} ({rating}), Zone: {new}")

    state["zone"] = new
    state["last_score"] = score
    state["last_check"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    save_state(state)


if __name__ == "__main__":
    main()
