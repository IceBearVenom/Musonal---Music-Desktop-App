$ErrorActionPreference = "Stop"

uv run pyinstaller --noconfirm --onefile --name backend `
  --paths . `
  --hidden-import sqlalchemy.dialects.sqlite `
  --collect-all ytmusicapi --collect-all yt_dlp --collect-submodules uvicorn `
  app/app.py

# Tauri wants the file named <name>-<target-triple>.exe
$triple = ((rustc -vV | Select-String '^host:').Line -split ' ')[1]
New-Item -ItemType Directory -Force ../src-tauri/binaries | Out-Null
Copy-Item dist/backend.exe "../src-tauri/binaries/backend-$triple.exe" -Force