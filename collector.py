import json
import ssl
import imaplib
import sqlite3
import base64
import logging
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

CONFIG = Path("/etc/mailcollector/accounts.json")
TOKEN = "/var/lib/mailcollector/gmail_token.json"
DATABASE = "/var/lib/mailcollector/state.sqlite3"
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)


def get_number(mail, name):
    status, data = mail.response(name)
    if data:
        for value in data:
            if value:
                return int(value)
    raise RuntimeError("Réponse IMAP manquante : " + name)


def get_gmail():
    credentials = Credentials.from_authorized_user_file(TOKEN, SCOPES)
    return build("gmail", "v1", credentials=credentials,
                 cache_discovery=False)


def get_label(gmail, email):
    labels = gmail.users().labels().list(userId="me").execute()
    for label in labels.get("labels", []):
        if label["name"] == email:
            return label["id"]

    result = gmail.users().labels().create(
        userId="me",
        body={
            "name": email,
            "labelListVisibility": "labelShow",
            "messageListVisibility": "show"
        }
    ).execute()
    return result["id"]


def open_database():
    db = sqlite3.connect(DATABASE)
    db.execute("""
        CREATE TABLE IF NOT EXISTS account_state (
            account_id TEXT PRIMARY KEY,
            uidvalidity INTEGER NOT NULL,
            last_uid INTEGER NOT NULL
        )
    """)
    db.commit()
    return db


def process_account(gmail, db, account):
    account_id = account["id"]
    email = account["email"]
    mail = None

    try:
        label_id = get_label(gmail, email)
        mail = imaplib.IMAP4_SSL(
            account["host"],
            int(account["port"]),
            ssl_context=ssl.create_default_context(),
            timeout=30
        )
        mail.login(email, account["password"])

        status, _ = mail.select("INBOX", readonly=True)
        if status != "OK":
            raise RuntimeError("Sélection INBOX impossible")

        uidvalidity = get_number(mail, "UIDVALIDITY")
        uidnext = get_number(mail, "UIDNEXT")

        row = db.execute(
            "SELECT uidvalidity, last_uid FROM account_state "
            "WHERE account_id = ?", (account_id,)
        ).fetchone()

        if row is None or row[0] != uidvalidity:
            last_uid = uidnext - 1
            db.execute("""
                INSERT OR REPLACE INTO account_state
                (account_id, uidvalidity, last_uid)
                VALUES (?, ?, ?)
            """, (account_id, uidvalidity, last_uid))
            db.commit()
            logging.info(
                "%s : position initiale enregistrée, ancien courrier ignoré",
                account_id
            )
            return

        last_uid = row[1]
        if uidnext - 1 <= last_uid:
            logging.info("%s : aucun nouveau message", account_id)
            return

        status, data = mail.uid(
            "SEARCH", None, f"UID {last_uid + 1}:{uidnext - 1}"
        )
        if status != "OK":
            raise RuntimeError("Recherche IMAP impossible")

        uids = sorted(int(x) for x in (data[0] or b"").split())

        for uid in uids:
            status, data = mail.uid("FETCH", str(uid), "(BODY.PEEK[])")
            if status != "OK":
                raise RuntimeError("Lecture IMAP impossible")

            raw = next(
                (item[1] for item in data
                 if isinstance(item, tuple) and isinstance(item[1], bytes)),
                None
            )
            if raw is None:
                raise RuntimeError("Message IMAP vide")

            encoded = base64.urlsafe_b64encode(raw).decode("ascii")

            imported = gmail.users().messages().import_(
                userId="me",
                body={"raw": encoded},
                internalDateSource="dateHeader",
                neverMarkSpam=True
            ).execute()

            gmail.users().messages().modify(
                userId="me",
                id=imported["id"],
                body={"addLabelIds": ["INBOX", label_id]}
            ).execute()

            db.execute(
                "UPDATE account_state SET last_uid = ? "
                "WHERE account_id = ?", (uid, account_id)
            )
            db.commit()
            logging.info("%s : message importé (UID %s)", account_id, uid)

        if not uids:
            logging.info("%s : aucun nouveau message", account_id)

    finally:
        if mail is not None:
            try:
                mail.logout()
            except Exception:
                pass


def main():
    with CONFIG.open(encoding="utf-8") as f:
        accounts = json.load(f)["accounts"]

    gmail = get_gmail()
    db = open_database()
    try:
        for account in accounts:
            if not account.get("enabled", False):
                continue
            try:
                process_account(gmail, db, account)
            except Exception as error:
                logging.error(
                    "%s : erreur %s",
                    account.get("id", "compte inconnu"),
                    type(error).__name__
                )
    finally:
        db.close()


if __name__ == "__main__":
    main()
