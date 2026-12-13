"""Offline unit tests for rcon_client.py password loading (#752)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_API_DIR = Path(__file__).resolve().parent
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))

import rcon_client  # noqa: E402


class TestLoadPassword(unittest.TestCase):
    def test_precedence_env_over_file_env_over_arg_over_default(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            env_file = Path(td) / "env.password"
            arg_file = Path(td) / "arg.password"
            default_file = Path(td) / "default.password"
            env_file.write_text("from-file-env\n", encoding="utf-8")
            arg_file.write_text("from-arg\n", encoding="utf-8")
            default_file.write_text("from-default\n", encoding="utf-8")

            with mock.patch.object(
                rcon_client, "default_password_path", return_value=default_file
            ):
                # 1. FACTOGENT_RCON_PASSWORD wins over everything.
                with mock.patch.dict(
                    os.environ,
                    {
                        "FACTOGENT_RCON_PASSWORD": "from-env",
                        "FACTOGENT_RCON_PASSWORD_FILE": str(env_file),
                    },
                    clear=False,
                ):
                    self.assertEqual(
                        rcon_client.load_password(arg_file), "from-env"
                    )

                # 2. FACTOGENT_RCON_PASSWORD_FILE wins over explicit path arg.
                with mock.patch.dict(
                    os.environ,
                    {
                        "FACTOGENT_RCON_PASSWORD": "",
                        "FACTOGENT_RCON_PASSWORD_FILE": f"  {env_file}  ",
                    },
                    clear=False,
                ):
                    self.assertEqual(
                        rcon_client.load_password(arg_file), "from-file-env"
                    )

                # 3. Explicit path arg wins over default when envs are blank.
                with mock.patch.dict(
                    os.environ,
                    {
                        "FACTOGENT_RCON_PASSWORD": "",
                        "FACTOGENT_RCON_PASSWORD_FILE": "   ",
                    },
                    clear=False,
                ):
                    self.assertEqual(
                        rcon_client.load_password(arg_file), "from-arg"
                    )

                # 4. Default path when path arg is None and envs are unset.
                with mock.patch.dict(
                    os.environ,
                    {
                        "FACTOGENT_RCON_PASSWORD": "",
                        "FACTOGENT_RCON_PASSWORD_FILE": "",
                    },
                    clear=False,
                ):
                    self.assertEqual(
                        rcon_client.load_password(None), "from-default"
                    )

    def test_missing_password_file_env_raises_system_exit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            missing = Path(td) / "no-such-password"
            arg_file = Path(td) / "arg.password"
            arg_file.write_text("unused\n", encoding="utf-8")
            with mock.patch.dict(
                os.environ,
                {
                    "FACTOGENT_RCON_PASSWORD": "",
                    "FACTOGENT_RCON_PASSWORD_FILE": str(missing),
                },
                clear=False,
            ):
                with self.assertRaises(SystemExit) as ctx:
                    rcon_client.load_password(arg_file)
            self.assertIn("missing RCON password file", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
