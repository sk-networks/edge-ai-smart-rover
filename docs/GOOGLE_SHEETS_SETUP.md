# Google Sheets Cloud Telemetry Setup

The rover logs every monitoring/spray stop to `logs/telemetry_local.csv` automatically. Follow these steps to enable real-time **Google Sheets** syncing over Wi-Fi.

---

## 1. Create a Google Sheet

1. Go to [Google Sheets](https://sheets.google.com) and create a blank spreadsheet named `SmartRover_Telemetry`.
2. Copy the **Spreadsheet ID** from the URL:
   ```text
   https://docs.google.com/spreadsheets/d/<THIS_IS_YOUR_SPREADSHEET_ID>/edit#gid=0
   ```
3. *(Optional)* Add these exact headers in Row 1 (the script also auto-creates them if blank):
   ```text
   Timestamp | Crop Row ID | Plant Stop ID | Soil Moisture (%) | Temperature (C) | Humidity (%) | Riped Fruits Detected | Unriped Fruits Detected | Infection Severity (%) | Action Taken
   ```

---

## 2. Create a Google Cloud Service Account

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create or select a project.
2. Enable both APIs:
   - **Google Sheets API**
   - **Google Drive API**
3. Go to **IAM & Admin → Service Accounts → Create Service Account**.
4. Name it `smart-rover-logger` and finish creation.
5. Open the created service account → **Keys** → **Add Key → Create new key → JSON**.
6. Download the JSON key file and save it on the rover as:
   ```text
   config/google_credentials.json
   ```
   > 🔒 **Security:** `config/google_credentials.json` is already in `.gitignore`. **Never** commit or push it to GitHub!

---

## 3. Share Your Sheet with the Service Account

1. Open `config/google_credentials.json` and copy the `client_email` address (e.g., `smart-rover-logger@my-project.iam.gserviceaccount.com`).
2. In your Google Sheet, click **Share**, paste that email, select **Editor**, and click **Send**.

---

## 4. Enable Sync in `config/config.yaml` (or `.env`)

Option A — edit `config/config.yaml`:
```yaml
telemetry:
  google_sheets:
    enabled: true
    credentials_path: "config/google_credentials.json"
    spreadsheet_id: "YOUR_SPREADSHEET_ID"
    worksheet_name: "Sheet1"
```

Option B — copy `.env.example` to `.env` (gitignored):
```ini
GOOGLE_SHEETS_SPREADSHEET_ID=YOUR_SPREADSHEET_ID
GOOGLE_CREDENTIALS_PATH=config/google_credentials.json
```

---

## 5. Offline Resilience

If field Wi-Fi disconnects mid-run:
- Records are still appended to `logs/telemetry_local.csv`.
- Unsent rows are buffered inside `logs/telemetry_queue.jsonl`.
- Call `telemetry.flush_offline_queue()` once connectivity returns to upload queued records automatically.
