# Automated Job Scheduling Guide (Windows Task Scheduler & Linux Cron)

This guide documents how to schedule the daily automated execution of the **MF Portfolio Analytics** pipeline (`run-all`), and how to verify that each scheduled run completed successfully.

---

## 1. Timing Strategy & AMFI Release Schedules

- **Market Timing**: Indian stock and debt markets close at 03:30 PM IST (Monday through Friday).
- **Publication**: NAVs are normally published by the evening of the same day.
- **Recommended Execution Time**: **05:00 AM IST (23:30 UTC)**, Tuesday through Saturday mornings.
  - Note: Windows Task Scheduler evaluates triggers using the computer's local system time (assumed IST).

---

## 2. Option A: Windows Task Scheduler (Local Development)

### 2.1 One-Line CLI Registration
Open PowerShell or Command Prompt and run (replace `<PROJECT_DIR>` with the absolute path to your local project directory):

```powershell
schtasks /create /tn "MFPortfolioAnalytics_Daily" /tr "cmd.exe /c <PROJECT_DIR>\scripts\run_scheduled.bat" /sc weekly /d TUE,WED,THU,FRI,SAT /st 05:00
```

### 2.2 Manual GUI Setup
1. Press `Win + R`, type `taskschd.msc`, and press Enter.
2. Click **Create Basic Task...** in the right-hand panel.
3. **Name**: `MFPortfolioAnalytics_Daily`
4. **Trigger**: Select **Weekly**, set time to `05:00:00 AM`, and check **Tuesday, Wednesday, Thursday, Friday, Saturday** (uses local computer time, assumed IST).
5. **Action**: Select **Start a Program**.
   - **Program/script**: `cmd.exe`
   - **Add arguments**: `/c <PROJECT_DIR>\scripts\run_scheduled.bat`
   - **Start in**: `<PROJECT_DIR>`
   *(Replace `<PROJECT_DIR>` with the absolute path to your local project directory).*
6. Click **Finish**.

---

## 3. Option B: Linux / WSL Cron Setup (Production Server)

Open your crontab editor:
```bash
crontab -e
```

Add the following cron line (replace `<PROJECT_DIR>` with your actual project directory path):
```cron
# Run MF Portfolio Analytics daily at 05:00 AM IST (23:30 UTC), Tuesday through Saturday morning
30 23 * * 1-5 cd <PROJECT_DIR> && <PROJECT_DIR>/.venv/bin/python -m pipeline.cli run-all >> <PROJECT_DIR>/logs/pipeline.log 2>&1
```

---

## 4. How to Verify a Scheduled Run

To confirm that the automated run succeeded, perform the following 4 checks:

### Check 1: Query the `pipeline_runs` Table in PostgreSQL
```sql
SET search_path TO analytics, public;
SELECT run_id, started_at, finished_at, status, funds_requested, funds_succeeded, rows_inserted, error_message
FROM pipeline_runs
ORDER BY run_id DESC
LIMIT 1;
```
- **Expected Status**: `SUCCESS`
- **Expected Funds**: `4 / 4`

### Check 2: Inspect the Log File & Exit Code
Check `logs/pipeline.log` for the terminal summary block:
```text
==========================================================================================
  ✓ Pipeline Run #X completed successfully with exit code 0!
==========================================================================================
```

### Check 3: Check Report & Export File Timestamps
Run in PowerShell:
```powershell
Get-Item reports/mf_portfolio_analytics_weekly_report.xlsx | Select-Object Name, LastWriteTime
Get-ChildItem exports/*.csv | Select-Object Name, LastWriteTime
```
Confirm the `LastWriteTime` reflects the recent morning run timestamp.

### Check 4: Check Streamlit Dashboard (Pipeline Observability)
Launch or refresh the Streamlit dashboard:
- Navigate to **Pipeline Observability**.
- Check the top metric cards:
  - **Latest Run ID**: Matches latest `run_id`.
  - **Run Status**: Green badge displaying `SUCCESS`.
  - **Audit Checks**: Confirms 9 checks evaluated with zero `FAIL` statuses.
