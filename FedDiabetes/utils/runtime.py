"""
Shared configuration and TLS resolution helpers for FedDiabetes.
"""

from __future__ import annotations

import os
from typing import Any, Dict

import yaml


def load_config(config_path: str = "config.yaml") -> Dict[str, Any]:
    """Load configuration dictionary from YAML file."""
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def resolve_tls_enabled(cfg: Dict[str, Any], no_tls: bool = False) -> bool:
    """Resolve whether TLS is enabled from CLI override, TLS_ENABLED env var, or config."""
    if no_tls:
        return False
    tls_env = os.environ.get("TLS_ENABLED")
    if tls_env is not None:
        return tls_env.strip().lower() in ("1", "true", "yes")
    return bool(cfg.get("tls", {}).get("enabled", False))
