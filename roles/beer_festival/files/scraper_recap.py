#!/usr/bin/python3
"""Send one plain-text recap for the systemd scraper run."""
import argparse
import json
import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path


def summarize(report, result):
    submitted = report.get("submitted")
    errors = report.get("errors") or []
    if submitted is None:
        return "Run failed", (
            f"No submission report was received (systemd result: {result}).\n"
            "Check journalctl -u homelab-beer-festival-scraper.service"
        )

    created = submitted["created"]
    title = f"{created} queued for review"
    if result != "success" or errors:
        title = "Incomplete run — " + title
    lines = [
        f"New suggestions queued: {created}",
        f"Skipped by the review queue: {submitted['skipped']}",
        f"Codex attempts: {report['attempts']} · Reported tokens: {report['tokens']:,}",
        f"Errors: {len(errors)} · Systemd result: {result}",
        "Review: https://festival-biere.fr/admin",
        "",
        "Candidates found before queue checks (includes repeats)",
    ]
    for key, label in (("new", "Festivals"), ("updates", "Date changes"),
                       ("attendance", "Brewery appearances")):
        rows = report.get(key) or []
        lines.append(f"{label}: {len(rows)}")
        for row in rows:
            name = row["name"]
            if key == "attendance":
                name += f" at {row['previous_name']}"
            lines.append(f"- {name} ({row['city']}) · {row['start_date']} to {row['end_date']}")
            lines.append(f"  {row['source_url']}")
    if errors:
        lines.append("Check journalctl -u homelab-beer-festival-scraper.service for errors.")
    return title, "\n".join(lines)


def send(config, title, body):
    message = EmailMessage()
    message["From"] = config["sender"]
    message["To"] = config["recipient"]
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain=config["sender"].split("@")[-1])
    message["Subject"] = f"Beer Festival — {title}"
    message.set_content(body)
    context = ssl.create_default_context()
    implicit = config["port"] == 465
    client = smtplib.SMTP_SSL if implicit else smtplib.SMTP
    with client(config["host"], config["port"], timeout=20,
                **({"context": context} if implicit else {})) as smtp:
        if not implicit:
            smtp.starttls(context=context)
        smtp.login(config["username"], config["password"])
        smtp.send_message(message)


def read_report():
    path = Path(os.environ["RUNTIME_DIRECTORY"]) / "report.json"
    try:
        report = json.loads(path.read_bytes())
        for error in report.get("errors") or []:
            print(error, file=sys.stderr)
        return summarize(report, os.environ["SERVICE_RESULT"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return summarize({}, os.environ["SERVICE_RESULT"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="send a test without running the scraper")
    args = parser.parse_args()
    config = json.loads(Path("/etc/homelab-beer-festival-mail.json").read_text())
    if args.test:
        title, body = "Delivery test", "Weekly recap delivery is configured. No research was run."
    else:
        title, body = read_report()
    print(title, file=sys.stderr)
    try:
        send(config, title, body)
    except (OSError, smtplib.SMTPException, ValueError) as error:
        sys.exit(f"Recap delivery failed ({type(error).__name__})")


if __name__ == "__main__":
    main()
