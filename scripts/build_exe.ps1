# Builds dist\Rewind\ with PyInstaller (run from the repo root in the project venv).
$ErrorActionPreference = "Stop"
pip install -e ".[gui,service,dev]"
pyinstaller --noconfirm --clean --name Rewind --windowed `
  --paths src `
  --collect-data rewind `
  --hidden-import rewind.collectors.windows `
  src\rewind\ui\app.py
pyinstaller --noconfirm --clean --name rewind-cli --console --paths src --collect-data rewind src\rewind\__main__.py
Write-Host "Built: dist\Rewind\Rewind.exe and dist\rewind-cli\rewind-cli.exe"
