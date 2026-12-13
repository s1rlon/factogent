"""Offline static wiring tests for factorio-api/compose/ (#752)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

_COMPOSE_DIR = Path(__file__).resolve().parent / "compose"
_COMPOSE_FILE = _COMPOSE_DIR / "docker-compose.yml"
_ENV_EXAMPLE = _COMPOSE_DIR / ".env.example"

# RFC1918 private LAN IPs must never be hardcoded in tracked compose files.
_PRIVATE_IP_RE = re.compile(
    r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|192\.168\.\d{1,3}\.\d{1,3}"
    r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"
)


class TestComposeWiring(unittest.TestCase):
    def test_run_monitor_service_wiring(self) -> None:
        text = _COMPOSE_FILE.read_text(encoding="utf-8")
        self.assertIn("\n  run-monitor:\n", text)
        self.assertIn("image: python:3.12-slim", text)
        self.assertIn("working_dir: /app", text)
        self.assertIn("restart: unless-stopped", text)
        expected_port = (
            '"${RUN_MONITOR_BIND:-127.0.0.1}:'
            '${RUN_MONITOR_PORT:-8765}:8765/tcp"'
        )
        self.assertIn(expected_port, text)

        # Required env wiring (file-env for password; never inline secret).
        self.assertIn("FACTOGENT_RCON_HOST: factorio", text)
        self.assertIn(
            "FACTOGENT_RCON_PASSWORD_FILE: /factorio/data/rcon.password", text
        )
        self.assertIn("FACTOGENT_SEED_FILE: /factorio/run-data/map-seed", text)
        self.assertIn('PYTHONDONTWRITEBYTECODE: "1"', text)
        self.assertNotIn("FACTOGENT_RCON_PASSWORD:", text)

        # Exact five :ro repo mounts + shared :ro stack volumes + state volume.
        expected_mounts = (
            "../../run-monitor:/app/run-monitor:ro",
            "../../factorio-mcp:/app/factorio-mcp:ro",
            "../../factorio-api:/app/factorio-api:ro",
            "../../goal-stack:/app/goal-stack:ro",
            "../../critic:/app/critic:ro",
            "factogent-data:/factorio/data:ro",
            "${RUN_DATA_DIR:-./run-data}:/factorio/run-data:ro",
            "run-monitor-state:/run-monitor-state",
        )
        for mount in expected_mounts:
            self.assertIn(mount, text, f"missing expected mount: {mount}")

        # Forbidden mounts: never expose cache, secrets, git, or world-state.
        for forbidden in (".cache", ".secrets", ".git", "world-state"):
            self.assertNotIn(
                forbidden, text, f"forbidden mount/ref present: {forbidden}"
            )

        # Named volume declared at top level.
        self.assertIn("\n  run-monitor-state:\n", text + "\n")

    def test_no_hardcoded_lan_ips_or_secrets(self) -> None:
        for path in (_COMPOSE_FILE, _ENV_EXAMPLE):
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(
                _PRIVATE_IP_RE.search(text),
                f"hardcoded RFC1918 IP found in {path.name}",
            )


if __name__ == "__main__":
    unittest.main()
