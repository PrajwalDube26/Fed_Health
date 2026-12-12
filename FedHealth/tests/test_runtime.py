import json
import os
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from utils.runtime import create_run_context, load_config, resolve_run_context, resolve_tls_enabled


class RuntimeTests(unittest.TestCase):
    def test_resolve_tls_enabled_respects_cli_and_env(self):
        cfg = {"tls": {"enabled": True}}
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TLS_ENABLED", None)
            self.assertTrue(resolve_tls_enabled(cfg))
            self.assertFalse(resolve_tls_enabled(cfg, no_tls=True))

        with patch.dict(os.environ, {"TLS_ENABLED": "false"}):
            self.assertFalse(resolve_tls_enabled(cfg))

        with patch.dict(os.environ, {"TLS_ENABLED": "true"}):
            self.assertTrue(resolve_tls_enabled({"tls": {"enabled": False}}))
            self.assertFalse(resolve_tls_enabled({"tls": {"enabled": False}}, no_tls=True))

    def test_aws_and_single_machine_profiles(self):
        aws_cfg = load_config("config.yaml", profile="aws_ec2")
        self.assertTrue(aws_cfg["tls"]["enabled"])
        self.assertEqual(aws_cfg["federated"]["server_bind_address"], "0.0.0.0:8080")
        self.assertEqual(aws_cfg["federated"]["min_clients"], 3)
        self.assertEqual(aws_cfg["data"]["num_clients"], 3)

        local_cfg = load_config("config.yaml", profile="single_machine")
        self.assertFalse(local_cfg["tls"]["enabled"])
        self.assertEqual(local_cfg["federated"]["server_address"], "127.0.0.1:8080")

    def test_create_and_resolve_run_context(self):
        tmp_path = Path("tests") / "_tmp_runtime"
        if tmp_path.exists():
            shutil.rmtree(tmp_path)
        tmp_path.mkdir(parents=True, exist_ok=True)
        try:
            config_path = tmp_path / "config.yaml"
            config_path.write_text(
                yaml.safe_dump(
                    {
                        "deployment": {"default_profile": "single_machine"},
                        "paths": {
                            "runs_dir": str(tmp_path / "runs"),
                            "latest_run_pointer": str(tmp_path / "runs" / "latest_run.json"),
                            "latest_manifest_path": str(tmp_path / "runs" / "latest_manifest.json"),
                        },
                    }
                ),
                encoding="utf-8",
            )

            cfg = load_config(config_path)
            context = create_run_context(cfg)
            resolved = resolve_run_context(cfg)

            self.assertEqual(context.run_id, resolved.run_id)
            self.assertTrue(Path(context.manifest_path).exists())
            latest_pointer = Path(cfg["paths"]["latest_run_pointer"])
            self.assertTrue(latest_pointer.exists())
            pointer_payload = json.loads(latest_pointer.read_text(encoding="utf-8"))
            self.assertEqual(pointer_payload["run_id"], context.run_id)
        finally:
            if tmp_path.exists():
                shutil.rmtree(tmp_path)


if __name__ == "__main__":
    unittest.main()
