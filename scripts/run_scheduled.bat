@echo off
REM scripts/run_scheduled.bat: Scheduled runner for MF Portfolio Analytics Pipeline
REM Replace <PROJECT_DIR> with the absolute path to your local project directory
cd /d "<PROJECT_DIR>"
call .venv\Scripts\activate.bat
python -m pipeline.cli run-all >> logs\pipeline.log 2>&1
exit /b %ERRORLEVEL%
