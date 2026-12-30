from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

CLIENT_FILE = "/etc/mailcollector/credentials.json"
TOKEN_FILE = "/var/lib/mailcollector/gmail_token.json"
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]

flow = InstalledAppFlow.from_client_secrets_file(CLIENT_FILE, SCOPES)
credentials = flow.run_local_server(
    host="127.0.0.1",
    port=8080,
    open_browser=False,
    access_type="offline",
    prompt="consent"
)

Path(TOKEN_FILE).write_text(credentials.to_json())
print("Autorisation Gmail réussie.")
print("Jeton enregistré dans :", TOKEN_FILE)
