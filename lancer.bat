@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe python -m venv .venv
.venv\Scripts\python -c "import streamlit, fastembed, rapidocr, pymupdf, docx, openpyxl" 2>nul || .venv\Scripts\python -m pip install -r requirements.txt
if not exist corpus .venv\Scripts\python creer_corpus.py
start "" /min powershell -NoProfile -Command "foreach($i in 1..90){if(Get-NetTCPConnection -LocalPort 8501 -State Listen -ErrorAction SilentlyContinue){Start-Process 'http://localhost:8501';break};Start-Sleep 1}"
.venv\Scripts\python -m streamlit run app.py --server.port 8501 --server.headless true
pause
