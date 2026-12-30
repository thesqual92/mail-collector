# Raspberry Pi Mail Collector

A lightweight email collector that copies new messages from multiple IMAP mailboxes (such as Free.fr and Orange.fr) into a Gmail account using the official Gmail API.

> Personal Raspberry Pi project. This repository contains **no real email addresses, passwords, OAuth credentials, or access tokens**.

## Features

- Configure multiple IMAP accounts in a single JSON file.
- Secure IMAP connections over TLS.
- Read the source `INBOX` in read-only mode.
- Import new messages only after each account has been initialized.
- Preserve message content and attachments during Gmail import.
- Apply a Gmail label matching the source email address.
- Track IMAP UIDs in a local SQLite database.
- Run automatically on a schedule using a systemd timer.

## New-message-only behavior

On the first run for an account, the collector records the latest current UID and skips all messages already present. Importing starts on subsequent runs.

When an account is added later, its first run also establishes a baseline. Existing messages in that mailbox are not imported.

If the server changes its `UIDVALIDITY` value, the collector resets that account's baseline and skips messages currently present, avoiding a bulk re-import.

## Requirements

- Raspberry Pi running Debian 12/13 or a compatible Linux distribution.
- Python 3 and `python3-venv`.
- IMAP access enabled for each source mailbox.
- A Gmail account and a Google Cloud project with the Gmail API enabled.
- An OAuth client of type **Desktop app**.

## Installation

Example installation under `/opt/mailcollector`:

```bash
sudo apt update
sudo apt install -y python3 python3-venv ca-certificates

sudo useradd --system --home-dir /var/lib/mailcollector \
  --create-home --shell /usr/sbin/nologin mailcollector

sudo mkdir -p /opt/mailcollector /etc/mailcollector \
  /var/lib/mailcollector /var/log/mailcollector

sudo chown mailcollector:mailcollector \
  /var/lib/mailcollector /var/log/mailcollector

sudo chmod 750 /etc/mailcollector

sudo python3 -m venv /opt/mailcollector/venv
sudo /opt/mailcollector/venv/bin/pip install -r requirements.txt
```

Copy `collector.py` into `/opt/mailcollector/`, then set its permissions:

```bash
sudo chown root:mailcollector /opt/mailcollector/collector.py
sudo chmod 750 /opt/mailcollector/collector.py
```

## Configure IMAP accounts

Copy the example configuration to `/etc/mailcollector/accounts.json` and edit it locally:

```bash
sudo cp examples/accounts.example.json /etc/mailcollector/accounts.json
sudo nano /etc/mailcollector/accounts.json

sudo chown root:mailcollector /etc/mailcollector/accounts.json
sudo chmod 640 /etc/mailcollector/accounts.json
```

Example structure:

```json
{
  "accounts": [
    {
      "id": "free1",
      "provider": "free",
      "enabled": true,
      "email": "source-address@example.net",
      "host": "imap.free.fr",
      "port": 993,
      "password": "SET_YOUR_PASSWORD_LOCALLY"
    }
  ]
}
```

For Orange, use `imap.orange.fr` on port `993`. Each account must have a unique `id`.

The configuration supports up to ten accounts; add more objects to the `accounts` array as needed.

Passwords containing `"` or `\\` must be escaped according to JSON syntax. Never commit your real `accounts.json` file.

## Gmail OAuth authorization

1. Enable the Gmail API in the Google Cloud project associated with your OAuth client.
2. Create and download an OAuth client of type **Desktop app**.
3. Copy the downloaded file to `/etc/mailcollector/credentials.json`.
4. Set secure permissions:

```bash
sudo chown root:mailcollector /etc/mailcollector/credentials.json
sudo chmod 640 /etc/mailcollector/credentials.json
```

5. Copy `authorize_gmail.py` to `/opt/mailcollector/` and run it once:

```bash
sudo -u mailcollector /opt/mailcollector/venv/bin/python \
  /opt/mailcollector/authorize_gmail.py
```

The authorization token is saved to `/var/lib/mailcollector/gmail_token.json`. The token file must be owned by `mailcollector` and have mode `600`.

The OAuth flow requires a browser and a local SSH tunnel to the Raspberry Pi (port 8080), depending on your administration setup.

## Initialize and start the collector

**Do not enable the timer before checking your configuration.**

Run the collector manually for the first time:

```bash
sudo -u mailcollector /opt/mailcollector/venv/bin/python \
  /opt/mailcollector/collector.py
```

This first run establishes the UID baseline for each enabled account and skips existing mail. Review the output before enabling the timer.

Install the systemd units:

```bash
sudo cp systemd/mailcollector.service /etc/systemd/system/
sudo cp systemd/mailcollector.timer /etc/systemd/system/
sudo systemctl daemon-reload
```

Enable automatic synchronization:

```bash
sudo systemctl enable --now mailcollector.timer
```

Check the timer and service logs:

```bash
systemctl status mailcollector.timer --no-pager
sudo journalctl -u mailcollector.service -n 50 --no-pager
```

Stop automatic synchronization:

```bash
sudo systemctl disable --now mailcollector.timer
```

## Data and security

- `accounts.json`, `credentials.json`, and `gmail_token.json` are secret files. Never commit them to Git.
- The SQLite state database is stored at `/var/lib/mailcollector/state.sqlite3`.
- The collector opens the source `INBOX` in read-only mode and fetches messages using `BODY.PEEK[]`. It does not mark source messages as read or delete them.
- Current behavior keeps messages on the Free/Orange source servers.
- The collector does not send messages to recipients; it imports them into the authorized Gmail mailbox.

## Known limitations

- Only the IMAP `INBOX` folder is monitored; other folders are not synchronized.
- Duplicate prevention relies on locally stored IMAP UIDs. A failure occurring after Gmail has accepted an import but before the UID is committed to SQLite can, in rare cases, cause the same message to be imported again on a later run. For critical use, implement stronger idempotency/recovery handling and fault-injection tests before deployment.
- Test with non-critical mailboxes first and monitor the logs.
- This project has not been audited for professional, high-availability, or compliance-sensitive use.

## Repository layout

```text
.
├── README.md
├── collector.py
├── authorize_gmail.py
├── requirements.txt
├── .gitignore
├── examples/
│   └── accounts.example.json
└── systemd/
    ├── mailcollector.service
    └── mailcollector.timer
```

## License

Choose and add a license before publishing if you want others to reuse, modify, or distribute this project.
