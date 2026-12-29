# Deployment Guide

## Desktop application (Windows)

### Development

```powershell
# 1. Set up engine
.\infrastructure\scripts\setup_engine.ps1

# 2. Set up desktop
.\infrastructure\scripts\setup_desktop.ps1

# 3. Start both together
.\infrastructure\scripts\dev.ps1
```

### Production build

```powershell
cd apps\desktop
npm run electron:build
# Installer output: apps\desktop\release\TallyBridge Setup 1.0.0.exe
```

The installer bundles the Python engine. No separate Python installation needed on the end-user machine.

## Cloud API (optional)

```bash
docker build -f infrastructure/docker/cloud-api.Dockerfile -t tallybridge-cloud .
docker run -p 8000:8000 tallybridge-cloud
```

Or with Docker Compose:

```bash
docker compose -f infrastructure/docker/docker-compose.yml up
```

## Environment variables (engine)

Copy `engine/.env.example` to `engine/.env` and configure:

```
ENGINE_PORT=8765
ENGINE_HOST=127.0.0.1
DATABASE_URL=sqlite:///./tallybridge.db
TALLY_HOST=127.0.0.1
TALLY_PORT=9000
DEBUG=false
CLOUD_ENABLED=false
```

## Tally prerequisites

- Enable Tally gateway server: `F12 → Advanced Configuration → Enable ODBC Server = Yes`
- Default port: 9000
- Ensure TallyPrime/ERP 9 is running and a company is loaded before attempting import
- Reference: [Tally integration prerequisites](https://help.tallysolutions.com/pre-requisites-for-integrations/)
