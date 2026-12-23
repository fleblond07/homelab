import unittest
from unittest.mock import patch

from roles.beer_festival.files import scraper_recap as recap


class RecapTests(unittest.TestCase):
    def test_candidate_counts_are_separate_from_queue_totals(self):
        row = dict(name="Chalon", city="Chalon-sur-Saône", start_date="2027-11-06",
                   end_date="2027-11-07", source_url="https://example.org/source")
        title, body = recap.summarize(dict(
            submitted={"created": 1, "skipped": 2}, attempts=4, tokens=12500,
            new=[row], updates=[row], attendance=[dict(row, name="Écume", previous_name="Expo")],
            errors=["private failure details"]), "exit-code")
        self.assertIn("Incomplete", title)
        self.assertIn("1 queued", title)
        for text in ("Écume at Expo", "12,500", row["source_url"], "2027-11-06", "Errors: 1"):
            self.assertIn(text, body)
        self.assertNotIn("private failure", body)

    def test_timeout_and_quiet_week_are_distinct(self):
        self.assertIn("timeout", recap.summarize({}, "timeout")[1])
        title, body = recap.summarize(dict(submitted={"created": 0, "skipped": 0},
                                          attempts=1, tokens=30, new=None), "success")
        self.assertEqual(title, "0 queued for review")
        self.assertIn("Festivals: 0", body)

    def test_tls_before_authentication(self):
        for port, client in ((587, "SMTP"), (465, "SMTP_SSL")):
            with patch.object(recap.smtplib, client) as connect:
                config = dict(host="mail.example.org", port=port, username="u", password="p",
                              sender="from@example.org", recipient="to@example.org")
                recap.send(config, "Test", "Écume")
                smtp = connect.return_value.__enter__.return_value
                actions = [call[0] for call in smtp.method_calls]
                self.assertEqual(actions, (["starttls"] if port == 587 else []) + ["login", "send_message"])
                message = smtp.send_message.call_args.args[0]
                self.assertEqual(message["To"], config["recipient"])
                self.assertIn("Écume", message.get_content())
