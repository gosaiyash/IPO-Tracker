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
- **Dual Registrar Automation**:
  - **Registrar A**: KFin Technologies (`https://ipostatus.kfintech.com/`)
  - **Registrar B**: MUFG Intime (`https://in.mpms.mufg.com/Initial_Offer/public-issues.html`)
- **Robust IPO Refresh System**:
  - Independent polling of both registrars.
  - Partial failure tolerance: if one registrar is down or rate-limited, existing cached records are preserved and the available registrar is updated cleanly.
- **Sequential Allotment Queue**:
  - Single active batch constraint to prevent server overloading.
  - Configurable cooldown delays (default 3–6s) between consecutive requests.
  - Pause, Resume, and Cancel batch controls.
  - Application restart recovery: lingering batches are cleanly marked as `INTERRUPTED` on startup without submitting duplicate lookups.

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

### 1. Setting Up Your Local App Password
- On first launch, the application will prompt you to set a local password.
- This password protects your dashboard session against unauthorized local access.
- Hashed using **PBKDF2-HMAC-SHA256** with 600,000 iterations (NIST recommendation).

### 2. Adding PAN Profiles
1. Navigate to **PAN Profiles** in the sidebar.
2. Click **Add PAN Profile**.
3. Enter an optional Display Name (e.g., `Self`, `Spouse`, `Family Member 1`).
4. Enter the 10-character PAN (`ABCDE1234F`).
5. Click **Encrypt & Save Profile**.
   - The PAN is immediately validated (`^[A-Z]{5}[0-9]{4}[A-Z]{1}$`).
   - The encrypted ciphertext (`v1:<nonce>:<ciphertext>`) and HMAC fingerprint are stored in `data/ipo_tracker.db`.
   - The PAN is masked (`ABCDE••••F`) before ever reaching the UI.

### 3. Refreshing the IPO List
1. On the **Dashboard**, click the prominent **Refresh IPO List** button.
2. The application queries KFin Technologies and MUFG Intime independently using headless Chromium.
3. Newly discovered IPO options are upserted into your local database.
4. If a registrar is temporarily unreachable, its previously cached IPOs are preserved without deletion.
5. A detailed summary report modal will display the exact number of options discovered, new listings, and any registrar-specific errors.

### 4. Running an Allotment Check
1. On any active IPO card, click **Check Allotment**.
2. A selection dialog opens:
   - Displays the IPO name and designated registrar.
   - All active saved PAN profiles are displayed with masked values.
   - **Select All** is enabled by default. You can deselect or customize which profiles to check.
3. Click **Start Sequential Check**.
4. The dashboard automatically switches to the **Active Batch** tab:
   - Live metrics (Total, Completed, Remaining, Failed).
   - Real-time progress bar.
   - Sequential execution indicator displaying the current masked PAN being verified.
   - Live controls: **Pause**, **Resume**, and **Cancel Batch**.
   - As each check completes, the result is saved directly into SQLite before advancing to the next job.

### 5. Result Classifications
- `ALLOTTED`: Official registrar confirmed positive allotment.
- `NOT_ALLOTTED`: Official registrar confirmed "No Record Found" or "Allotment status was not found".
- `PENDING`: Registrar indicates allotment is under process.
- `MANUAL_VERIFICATION_REQUIRED`: Registrar presented a CAPTCHA or human-verification prompt. The job pauses and does not blindly resubmit.
- `CHECK_FAILED`: Network timeout, server error, or access block (WAF/403/429).
- `UNKNOWN`: Unrecognized DOM or unexpected response.

### 6. Browsing History & Exporting CSV
1. Navigate to **History & Export**.
2. Filter previous lookups by IPO, registrar, status, or date.
3. Click **Export CSV** to download a CSV report.
4. **Security Assurance**: Exported CSV files strictly contain masked PANs (`ABCDE••••F`), preventing accidental leakage when sharing records.

---

## Backup and Disaster Recovery

### Key & Database Files
All persistent data resides in the `data/` directory:
- `data/ipo_tracker.db`: SQLite database containing profiles, IPO listings, and allotment records.
- `data/master.key.dpapi`: Master encryption key protected by Windows DPAPI.
- `data/hmac.key.dpapi`: Secret key used for duplicate PAN fingerprinting.

### Secure Backup Procedure
1. Close the application.
2. Back up `data/ipo_tracker.db` to a secure location.
3. Because DPAPI keys are encrypted under your Windows user account credentials, they can only be decrypted when logged in as the same Windows user on the same machine.
4. **Moving to a new Windows PC**:
   - To migrate to a different computer, export your PAN profiles to an encrypted archive before re-adding them on the new PC, or migrate the Windows user profile.
   - If `master.key.dpapi` is deleted, the application fails closed and will refuse to read existing records rather than corrupting them.

---

## Diagnostics and Testing

### Diagnostic Visible Browser Mode
If a registrar returns unexpected results or challenges:
1. Navigate to **Settings** in the application.
2. Uncheck **Headless Browser Mode**.
3. Click **Save Settings**.
4. When running allotment checks, a visible Chromium window will open so you can inspect the exact registrar interaction in real time.

### Running Automated Tests
Run the complete automated test suite (all unit tests, encryption tests, and API tests use mocked HTML fixtures and run completely offline):
```cmd
python -m pytest -v
```

---

## Security Architecture & Anti-Abuse Standards

- **OWASP ASVS / MASVS Compliance**: Follows secure-by-default development principles, zero secrets in source code, strict input schemas, and AEAD cryptography.
- **Rate-Limiting Respect**: Uses configurable delays (3–6s random jitter) and sequential processing.
- **No CAPTCHA Bypass**: Does not use illegal bypass services, OCR circumventions, or bot stealth spoofers. When human verification appears, the tool gracefully reports `MANUAL_VERIFICATION_REQUIRED`.

---

## Known Limitations

1. **Registrar Availability**: Registrars occasionally experience heavy traffic spikes or maintenance during major mainboard allotment days. The application preserves your cached listings and allows retrying once the registrar stabilizes.
2. **CAPTCHA Challenges**: If a registrar activates mandatory visual CAPTCHAs for all queries, automated checks will pause with `MANUAL_VERIFICATION_REQUIRED`. In such cases, use the official website manually.
3. **Local PC Boundary**: The service binds strictly to `127.0.0.1`. It is designed as a personal single-user workstation tool and should not be reverse-proxied to public networks.

---

## License

Personal and Educational Use.
