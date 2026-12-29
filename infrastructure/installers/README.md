# Windows Installer

TallyBridge ships as a single Windows NSIS installer built with `electron-builder`.

## Build installer

```powershell
cd apps/desktop
npm run electron:build
```

The installer is output to `apps/desktop/release/`.

## What the installer packages

- Electron renderer (React UI)
- Electron main process
- Python engine (bundled as `resources/engine/`)
- Python virtual environment (pre-built for Windows x64)

## Installer behaviour

- One-click install with optional directory selection
- Registers TallyBridge in Windows Add/Remove Programs
- Does NOT require internet access post-install
- Does NOT require TallyPrime/ERP9 to be running at install time

## Notes

- Build the Python venv on a Windows x64 machine before packaging
- Include `tesseract-ocr` portable binary if OCR is needed offline
