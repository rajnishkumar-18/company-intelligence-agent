import json
import os
from datetime import UTC, datetime

import gspread
from google.oauth2.service_account import Credentials

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def get_worksheet():
    json_env = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    if json_env:
        creds_dict = json.loads(json_env)
        creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
    else:
        creds = Credentials.from_service_account_file("service_account.json", scopes=SCOPES)

    client = gspread.authorize(creds)
    sheet = client.open_by_key(os.environ["GOOGLE_SHEET_ID"])
    return sheet.sheet1


def get_pending_rows(force: bool = False) -> list[dict]:
    ws = get_worksheet()
    rows = ws.get_all_records()
    pending = []
    for idx, row in enumerate(rows, start=2):
        name = str(row.get("company_name", "")).strip()
        website = str(row.get("website", "")).strip()
        status = str(row.get("status", "")).strip().upper()
        if not name:
            continue
        if force or status in ("", "PENDING", "FAILED"):
            if website and not website.startswith("http"):
                website = "https://" + website
            pending.append({"row_index": idx, "name": name, "website": website})
    return pending


def write_verdict_to_sheet(row_index: int, status: str, verdict: dict | None = None):
    ws = get_worksheet()
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    if verdict:
        evidence_str = " | ".join(verdict["evidence"])
        values = [[
            status,
            verdict["fit_call"],
            verdict["confidence"],
            f"{verdict['reasoning']} || Evidence: {evidence_str}",
            verdict["follow_up_question"],
            now,
        ]]
        ws.update(range_name=f"C{row_index}:H{row_index}", values=values)
    else:
        ws.update(range_name=f"C{row_index}", values=[[status]])