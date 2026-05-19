"""Common auth module – reads credentials from .secrets file."""

import base64
import configparser
import os
import requests

_cfg = configparser.ConfigParser()
_cfg.read(os.path.join(os.path.dirname(__file__), ".secrets"))

JIRA_URL = _cfg.get("jira", "url").rstrip("/")
JIRA_EMAIL = _cfg.get("jira", "email")
JIRA_TOKEN = _cfg.get("jira", "token")

# Explicitly build Basic auth header (email:api-token)
_creds = base64.b64encode(f"{JIRA_EMAIL}:{JIRA_TOKEN}".encode()).decode()

session = requests.Session()
session.headers.update({
    "Authorization": f"Basic {_creds}",
    "Accept": "application/json",
    "Content-Type": "application/json",
})
