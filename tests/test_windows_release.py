"""Exercise the release gate with a fictional Actions run and no network calls."""
import hashlib
import io
import json
import subprocess
from zipfile import ZipFile

import pytest

from scripts.check_windows_release import REQUIRED_JOBS, verify_windows

INSTALLER = "eRechnung-1.5.0-windows-x64-beta.1-setup.exe"
COMMIT = "a" * 40


def test_windows_run_required_only_for_publishing_shared_releases(monkeypatch):
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: pytest.fail("Unexpected API call"))
    assert verify_windows("1.3.2", COMMIT, "", True, []) == {}
    assert verify_windows("1.5.0", COMMIT, "", False, []) == {}
    with pytest.raises(ValueError, match="requires windows_run_id"):
        verify_windows("1.4.0", COMMIT, "", True, [])
    with pytest.raises(ValueError, match="numeric"):
        verify_windows("1.5.0", COMMIT, "123/other", False, [])


@pytest.mark.parametrize("failure", [
    None, "commit", "workflow", "failed", "pr", "expired", "different-run", "duplicate",
    "archive", "checksum", "version", "readme", "missing", *sorted(REQUIRED_JOBS),
])
def test_windows_verification(monkeypatch, failure):
    installer = INSTALLER.replace("1.5.0", "1.4.0") if failure == "version" else INSTALLER
    content = b"fictional bytes"
    checksum = "0" * 64 if failure == "checksum" else hashlib.sha256(content).hexdigest()
    files = {installer: content, installer + ".sha256": f"{checksum}  {installer}\r\n".encode(),
             "README-Beta.txt": b"Windows Beta"}
    archive = io.BytesIO()
    with ZipFile(archive, "w") as zipped:
        for name, value in files.items():
            zipped.writestr(name, value)

    def digest(raw):
        return "sha256:" + hashlib.sha256(raw).hexdigest()

    run = dict(id=123, name="Windows Beta", path=".github/workflows/windows-beta.yml",
               event="workflow_dispatch", head_sha=COMMIT, status="completed", conclusion="success")
    if failure == "commit":
        run["head_sha"] = "b" * 40
    if failure == "workflow":
        run["path"] = ".github/workflows/ci.yml"
    if failure == "failed":
        run["conclusion"] = "failure"
    if failure == "pr":
        run["event"] = "pull_request"
    jobs = [dict(name=name, conclusion="skipped" if name == failure else "success") for name in REQUIRED_JOBS]
    artifact = dict(name="eRechnung-Windows-x64-Beta", id=456, expired=failure == "expired",
                    digest=digest(archive.getvalue()), workflow_run={"id": 789 if failure == "different-run" else 123})
    artifacts = [artifact, artifact] if failure == "duplicate" else [artifact]
    responses = {"runs/123": run, "runs/123/jobs?per_page=100": {"jobs": jobs},
                 "runs/123/artifacts?per_page=100": {"artifacts": artifacts}}

    def api(cmd):
        assert cmd[:2] == ["gh", "api"]
        return json.dumps(responses[cmd[2].split("/actions/")[1]])

    def download(cmd, *, stdout, check):
        assert check and cmd == ["gh", "api", "repos/{owner}/{repo}/actions/artifacts/456/zip"]
        stdout.write(b"changed" if failure == "archive" else archive.getvalue())

    monkeypatch.setattr(subprocess, "check_output", api)
    monkeypatch.setattr(subprocess, "run", download)
    assets = [dict(name=name, digest=digest(raw)) for name, raw in files.items()]
    if failure == "readme":
        assets[-1]["digest"] = digest(b"changed")
    if failure == "missing":
        assets.pop(0)
    if failure:
        with pytest.raises(ValueError):
            verify_windows("1.5.0", COMMIT, "123", True, assets)
    else:
        expected = {a["name"]: a["digest"] for a in assets}
        assert verify_windows("1.5.0", COMMIT, "123", False, assets) == expected
        assert verify_windows("1.5.0", COMMIT, "123", True, assets) == expected
