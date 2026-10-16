# IPO Tracker — Personal IPO Allotment Monitor

**IPO Tracker** is a local-first, privacy-focused desktop web application designed for Windows 10/11. It allows individuals and families to securely store multiple PAN profiles, discover live IPO listings from official registrars, and sequentially verify allotment statuses using Playwright browser automation.

---

## Key Highlights

- **Local-First & Loopback Only**: Strictly binds to `127.0.0.1:8090` (configurable via `PORT` environment variable). Never exposes ports externally or creates public tunnels.
- **Hardware-Grade Cryptography**: 
  - PANs are encrypted with **AES-256-GCM** (authenticated AEAD) with a unique 96-bit random nonce per encryption.
  - Master keys and HMAC secrets are protected by **Windows DPAPI** (`CryptProtectData`), bound to your Windows user account.
  - Duplicate PAN detection uses a keyed **HMAC-SHA256 fingerprint** with a separate secret (never unsalted hashes).
  - Strict masking: only masked PANs (`ABCDE••••F`) are ever displayed on the UI, saved in database check records, output in server logs, or exported to CSV. Plaintext is decrypted solely in-memory during the Playwright form-fill step.
- **Triple Registrar Automation**:
  - **Registrar 1**: KFin Technologies (`https://ipostatus.kfintech.com/`)
  - **Registrar 2**: MUFG Intime (`https://in.mpms.mufg.com/Initial_Offer/public-issues.html`)
  - **Registrar 3**: Bigshare Services (`https://www.bigshareonline.com/ipo_allotment_status.aspx`)
    - Configured with official 3-server ordered fallback:
      - **Server 1 (Primary)**: `https://ipo.bigshareonline.com/`
      - **Server 2 (First Fallback)**: `https://ipo1.bigshareonline.com/`
      - **Server 3 (Second Fallback)**: `https://ipo2.bigshareonline.com/`
- **Robust IPO Refresh System**:
  - Independent polling of all three registrars.
  - Partial failure tolerance: if one or two registrars are down or rate-limited, existing cached records are preserved and the available registrars are updated cleanly.
- **Sequential Allotment Queue**:
  - Single active batch constraint to prevent server overloading.
  - Configurable cooldown delays (default 3–6s) between consecutive requests.
  - Pause, Resume, and Cancel batch controls.
  - Application restart recovery: lingering batches are cleanly marked as `INTERRUPTED` on startup without submitting duplicate lookups.
  - Server source transparency: audit metadata records the exact server trail (`Server 1 -> Server 2`), attempt count, and successful server for every check.

---

## Bigshare Services Integration & Server Fallback Architecture

### Official Entry Point & Server Endpoints
Bigshare Services provides an official portal page (`https://www.bigshareonline.com/ipo_allotment_status.aspx`) directing traffic to three high-capacity query servers configured in centralized application settings (`app/config.py`):
1. **Server 1 (Primary)**: `https://ipo.bigshareonline.com/`
2. **Server 2 (First fallback)**: `https://ipo1.bigshareonline.com/`
3. **Server 3 (Second fallback)**: `https://ipo2.bigshareonline.com/`

### Sequential Fallback Workflow
When refreshing Bigshare IPO listings or checking allotment for a PAN profile, the application follows an ordered, deterministic sequence:
$$\text{Server 1 (Primary)} \longrightarrow \text{Server 2 (Fallback 1)} \longrightarrow \text{Server 3 (Fallback 2)}$$

#### Fallback Rules
1. **Recoverable Failures (Trigger Fallback)**:
   - Network connection timeouts or DNS drops.
   - HTTP 5xx responses (500, 502, 503, 504).
   - Bigshare server load shedding status (`WARMING`).
   - Missing or broken form controls (e.g., `#ddlCompany` dropdown failing to render).
   - Before moving to the next server, the browser context and page are cleanly reset (`about:blank`) to avoid cross-server state contamination.
2. **Definitive Outcomes (Stop Fallback Immediately)**:
   - `ALLOTTED`: Valid positive allotment (>0 shares) stops immediately. Alternate servers are NOT contacted.
   - `NOT_ALLOTTED`: Valid negative result ("No Record Found", 0 shares allotted) stops immediately. Negative results are definitive and are NEVER treated as technical failures.
   - `PENDING`: Registrar confirms allotment is under processing.
3. **Security Restrictions (Stop Automation Immediately)**:
   - HTTP 403, HTTP 429, WAF blocks, or explicit "Access Denied" headers terminate automated checks immediately. Alternate servers are **never** used to circumvent access controls or rate limits.
   - If a CAPTCHA challenge appears, the check returns `MANUAL_VERIFICATION_REQUIRED` and pauses.
4. **All Three Servers Unavailable**:
   - If all 3 configured servers fail, the job returns `CHECK_FAILED` with the actionable message:
     *"Unable to check the allotment right now. All three Bigshare servers failed. Please try again later or verify directly on the official website."*
   - A failed attempt is **never** converted into a negative allotment result (`NOT_ALLOTTED`).
   - For IPO refresh, existing cached Bigshare IPOs are preserved intact without overwriting or clearing records.

### Audit & Fallback Metadata
Every allotment check executed against Bigshare stores fallback telemetry in SQLite (`allotment_checks` table):
- `server_attempted`: The full sequence of servers attempted (e.g. `Server 1 -> Server 2`).
- `successful_server`: The exact server that supplied the definitive result (e.g. `Server 2 (https://ipo1.bigshareonline.com/)`).
- `attempt_count`: Number of servers attempted (1, 2, or 3).
- `started_at` & `completed_at`: High-precision ISO timestamps for check duration auditing.

---

## System Requirements

- **Operating System**: Windows 10 or Windows 11 (64-bit)
- **Python**: Python 3.10, 3.11, 3.12, 3.13, or 3.14
- **Browser**: Chromium (installed via Playwright)
- **Network**: Internet access required only when syncing live registrar listings or checking allotment. All historical browsing works completely offline.

---

## Quick Start Guide

### 1. Clone or Extract the Repository
Open PowerShell or Command Prompt in the project folder:
```cmd
cd c:\Users\DELL\Downloads\IPO
```

### 2. Create and Activate Virtual Environment (Recommended)
```cmd
python -m venv .venv
call .venv\Scripts\activate.bat
```

### 3. Install Dependencies
```cmd
pip install -r requirements.txt
```

### 4. Install Playwright Chromium Browser
```cmd
playwright install chromium
```

### 5. Launch the Application
Double-click `run.bat` or run:
```cmd
run.bat
```
Alternatively, launch directly via Python (specify custom port if desired):
```cmd
python -m uvicorn app.main:app --host 127.0.0.1 --port 8090
```

Open your browser and navigate to:
```
http://127.0.0.1:8090
```

---

## Detailed Usage Instructions

### 1. Adding PAN Profiles
1. Navigate to **PAN Profiles** in the sidebar.
2. Click **Add PAN Profile**.
3. Enter an optional Display Name (e.g., `Self`, `Spouse`, `Family Member 1`).
4. Enter the 10-character PAN (`ABCDE1234F`).
5. Click **Encrypt & Save Profile**.
   - The PAN is immediately validated (`^[A-Z]{5}[0-9]{4}[A-Z]{1}$`).
   - The encrypted ciphertext (`v1:<nonce>:<ciphertext>`) and HMAC fingerprint are stored in `data/ipo_tracker.db`.
   - The PAN is masked (`ABCDE••••F`) before ever reaching the UI.
   - You can view, update the display name or PAN number, or toggle active/inactive status at any time.

### 2. Refreshing the IPO List
1. On the **Dashboard**, click the prominent **Refresh IPO List** button.
2. The application queries KFin Technologies, MUFG Intime, and Bigshare Services (via 3-server fallback) independently using headless Chromium.
3. Newly discovered IPO options are upserted into your local database.
4. If any registrar is temporarily unreachable, its previously cached IPOs are preserved without deletion.
5. A detailed summary report modal displays the exact count of options discovered, new listings, and any registrar-specific errors.

### 3. Running an Allotment Check
1. On any active IPO card, click **Check Allotment**.
2. A selection dialog opens:
   - Displays the IPO name and designated registrar (KFin, MUFG, or Bigshare Services).
   - All active saved PAN profiles are displayed with masked values.
   - **Select All** is enabled by default. You can deselect or customize which profiles to check.
3. Click **Start Sequential Check**.
4. The dashboard automatically switches to the **Active Batch** tab:
   - Live metrics (Total, Completed, Remaining, Failed).
   - Real-time progress bar.
   - Sequential execution indicator displaying the current masked PAN being verified.
   - Live controls: **Pause**, **Resume**, and **Cancel Batch**.
   - For Bigshare checks, the live batch view and history display the exact server being attempted and the server that supplied the result (e.g. `Server 1 (Primary)`).
   - As each check completes, the result is saved directly into SQLite before advancing to the next job.

### 4. Result Classifications
- `ALLOTTED`: Official registrar confirmed positive allotment (>0 shares).
- `NOT_ALLOTTED`: Official registrar confirmed "No Record Found", 0 shares allotted, or not found.
- `PENDING`: Registrar indicates allotment is under process.
- `MANUAL_VERIFICATION_REQUIRED`: Registrar presented a CAPTCHA, rate limit, or human-verification prompt. The job pauses and does not blindly resubmit.
- `CHECK_FAILED`: Network timeout, server error, or access block (WAF/403/429).
- `UNKNOWN`: Unrecognized DOM or unexpected response.

### 5. Browsing History & Exporting CSV
1. Navigate to **History & Export**.
2. Filter previous lookups by IPO, registrar (All, KFin, MUFG, Bigshare), status, or date.
3. Inspect the "Server Used" column to see which endpoint served each result.
4. Click **Export CSV** to download a CSV report.
5. **Security Assurance**: Exported CSV files strictly contain masked PANs (`ABCDE••••F`), preventing accidental leakage when sharing records.

---

## Backup and Disaster Recovery

### Key & Database Files
All persistent data resides in the `data/` directory:
- `data/ipo_tracker.db`: SQLite database containing profiles, IPO listings, and allotment records.
- `data/master.key.dpapi`: Master encryption key protected by Windows DPAPI.
- `data/hmac.key.dpapi`: Secret key used for duplicate PAN fingerprinting.

### Safe Schema Migrations
The application includes automatic non-destructive SQLite schema migrations on startup. New columns (`server_attempted`, `successful_server`, `attempt_count`, `started_at`, `completed_at`) are appended to existing databases safely without dropping tables or altering previous user records.

---

## Diagnostics and Testing

### Diagnostic Visible Browser Mode
If a registrar returns unexpected results or challenges:
1. Navigate to **Settings** in the application.
2. Uncheck **Headless Browser Mode**.
3. Click **Save Settings**.
4. When running allotment checks, a visible Chromium window will open so you can inspect the exact registrar interaction in real time.

### Running Automated Tests
Run the complete automated test suite (50 tests covering all registrars, 3-server fallback, encryption, API, and worker lifecycle):
```cmd
python -m pytest -v
```

To run individual test suites:
- **Bigshare Adapter Tests**:
  ```cmd
  python -m pytest tests/test_bigshare_adapter.py -v
  ```
- **Bigshare 3-Server Fallback Tests**:
  ```cmd
  python -m pytest tests/test_bigshare_fallback.py -v
  ```
- **Bigshare IPO Refresh & Partial Isolation Tests**:
  ```cmd
  python -m pytest tests/test_bigshare_ipo_refresh.py -v
  ```

---

## Security Architecture & Anti-Abuse Standards

- **OWASP ASVS / MASVS Compliance**: Follows secure-by-default development principles, zero secrets in source code, strict input schemas, and AEAD cryptography.
- **Privacy Assurance**: Plaintext PANs are never written to disk, never logged to terminal or files, never returned in API check histories, and never included in error messages or URLs.
- **Rate-Limiting Respect**: Uses configurable delays (3–6s random jitter) and sequential processing.
- **No CAPTCHA Bypass**: Does not use illegal bypass services, OCR circumventions, or bot stealth spoofers. When human verification appears, the tool gracefully reports `MANUAL_VERIFICATION_REQUIRED`.
- **Safe Fallback**: Fallback is implemented purely for technical service reliability (DNS failure, timeouts, HTTP 5xx) and will never retry access-denied, HTTP 403, or rate-limited responses across alternate servers.

---

## Known Limitations

1. **Registrar Availability**: Registrars occasionally experience heavy traffic spikes or maintenance during major mainboard allotment days. The application preserves your cached listings and allows retrying once the registrar stabilizes.
2. **CAPTCHA Challenges**: If a registrar activates mandatory visual CAPTCHAs for all queries, automated checks will pause with `MANUAL_VERIFICATION_REQUIRED`. In such cases, use the official website manually.
3. **Local PC Boundary**: The service binds strictly to `127.0.0.1`. It is designed as a personal single-user workstation tool and should not be reverse-proxied to public networks.

---

## License

Personal and Educational Use.
