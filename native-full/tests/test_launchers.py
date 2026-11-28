import importlib.util
import json
import os
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2] / "build/package"
spec = importlib.util.spec_from_file_location("full_launcher", ROOT / "deploy/windows-full/launcher.py")
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)

@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "STATE", tmp_path)
    monkeypatch.setattr(launcher, "CONFIG", tmp_path / "api.json")
    monkeypatch.setattr(launcher, "WORKER_CONFIG", tmp_path / "worker.json")
    return tmp_path

def test_configuration_keeps_keys_on_update(state):
    config = launcher.new_config("https://mobile.example.com/", "https://api.example.com")
    launcher.save_config(config)
    again = launcher.read_config()
    assert again == config
    launcher.save_config(again)
    assert launcher.read_config()["encryption_key"] == config["encryption_key"]
    assert launcher.read_config()["secret_key"] == config["secret_key"]
    assert not (state / "api.json.tmp").exists()

@pytest.mark.parametrize("url", ["http://api.example.com","https://user:pw@api.example.com",
    "https://api.example.com/api","https://api.example.com?a=b","https://api.example.com:0"])
def test_rejects_unsafe_public_origins(url):
    with pytest.raises(ValueError):
        launcher.origin(url)

def test_duplicate_instance_cannot_run_or_upgrade(state):
    with launcher.runtime_lock():
        with pytest.raises(ValueError):
            with launcher.runtime_lock():
                pytest.fail("Concurrent launcher allowed")
    with launcher.runtime_lock():
        pass

def test_child_environments_do_not_inherit_other_backend_credentials(state, monkeypatch):
    monkeypatch.setenv("TFCC_DATABASE_URL", "stale")
    monkeypatch.setenv("TFCC_WORKER_CREDENTIAL", "old-worker")
    monkeypatch.setenv("TUNNEL_TOKEN", "old-tunnel")
    cfg = launcher.new_config("https://app.pages.dev","https://api.example.com")
    api = launcher.api_env(cfg)
    worker = launcher.worker_env(cfg, "synthetic-credential")
    assert api["TFCC_ENV"] == "production"
    assert api["TFCC_COOKIE_SECURE"] == "true"
    assert "TFCC_WORKER_CREDENTIAL" not in api
    assert "TUNNEL_TOKEN" not in api
    assert "TFCC_DATABASE_URL" not in worker
    assert worker["TFCC_WORKER_CONTROL_PLANE_URL"] == "http://127.0.0.1:8787"
    assert worker["TFCC_WORKER_CREDENTIAL"] == "synthetic-credential"

def test_rejects_database_identity_edits(state):
    cfg=launcher.new_config("https://app.pages.dev","https://api.example.com")
    cfg["db_name"]="postgres"
    launcher.save_config(cfg)
    with pytest.raises(ValueError):
        launcher.read_config()

def test_worker_credential_is_stored_separately(state):
    assert launcher.read_worker() is None
    launcher.secret_file(launcher.WORKER_CONFIG, json.dumps({"credential":"synthetic-only"}))
    assert launcher.read_worker()=="synthetic-only"
    assert not launcher.CONFIG.exists()
