# factogent

An AI that plays Factorio. Delivery agents build this repo; the **player harness** (`player/`) runs locally against private RCON. Start with [`AGENTS.md`](AGENTS.md) and [`docs/overview.md`](docs/overview.md).

## Install `factogent-api` (desktop)

The RCON bridge mod is **not** on the Factorio mod portal — “sync mods with server” cannot fetch it.

1. Download the latest `factogent-api_*.zip` from [Releases](https://github.com/s1rlon/factogent/releases).
2. Unzip / drop the `factogent-api_<version>/` folder into your desktop Factorio `mods/` directory and enable the mod.
3. Desktop Factorio must match the demo host `FACTORIO_VERSION` (default **2.1.25**) and Space Age expansion mods (`elevated-rails`, `quality`, `recycler`, `space-age`).

**Windows one-shot for steps 1–2:** [`factorio-api/scripts/install-factogent-api-mod.cmd`](factorio-api/scripts/install-factogent-api-mod.cmd) — double-click it or run it from cmd; it wraps [`install-factogent-api-mod.ps1`](factorio-api/scripts/install-factogent-api-mod.ps1) and handles the execution-policy flag for you. It resolves the latest release (highest version, sha256-verified) and installs it into `%APPDATA%\Factorio\mods`; pass `-Version` to pin, `-Force` to reinstall, `-ModsDir` to override the target:

```
install-factogent-api-mod.cmd
```

Direct PowerShell equivalent (the `-ExecutionPolicy Bypass` is required unless your machine's policy allows scripts):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\factorio-api\scripts\install-factogent-api-mod.ps1
```

Join-and-watch client prep and LAN Compose: [`docs/operations.md`](docs/operations.md#join-and-watch-demos-capability-gates). Automated Releases: push to `main` that touches the mod tree or `.github/workflows/release-factogent-api.yml` (version bump, or unchanged version with missing tag); optional Actions **workflow_dispatch** for the same recovery path.
