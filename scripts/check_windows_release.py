"""Verify a Windows Beta run and its release files without running the installer."""
import hashlib
import json
import re
import subprocess
import tempfile
import zipfile

REQUIRED_JOBS = {
    "build", "Installed app on Windows10 x64", "Installed app on Windows11 x64",
    "installed-app (windows-11-arm, Windows11, Arm64)",
    "installed-app (windows-2022, Server, X64)",
    "installed-app (windows-2025, Server, X64)",
}


def _api(path):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{{owner}}/{{repo}}/actions/{path}"]))


def _file_digests(artifact, version):
    installer = f"eRechnung-{version}-windows-x64-beta.1-setup.exe"
    checksum = installer + ".sha256"
    files = {installer, checksum, "README-Beta.txt"}
    # Hash the downloaded ZIP before inspecting any member. Never extract or
    # execute its contents on the release runner.
    with tempfile.TemporaryFile() as archive:
        path = f"repos/{{owner}}/{{repo}}/actions/artifacts/{artifact['id']}/zip"
        subprocess.run(["gh", "api", path], stdout=archive, check=True)
        archive.seek(0)
        if "sha256:" + hashlib.file_digest(archive, "sha256").hexdigest() != artifact["digest"]:
            raise ValueError("Windows artifact digest mismatch")
        with zipfile.ZipFile(archive) as zipped:
            if sorted(zipped.namelist()) != sorted(files):
                raise ValueError("Unexpected Windows artifact contents or installer version")
            digests = {}
            for name in sorted(files):
                with zipped.open(name) as member:
                    digests[name] = "sha256:" + hashlib.file_digest(member, "sha256").hexdigest()
            if zipped.read(checksum).decode("ascii").split() != [digests[installer].removeprefix("sha256:"), installer]:
                raise ValueError("Windows installer checksum or filename mismatch")
    return digests


def verify_windows(version, commit, run_id, publish, assets):
    """Return only the hashes proven to match the tested artifact and the draft."""
    if not run_id:
        if publish and tuple(map(int, version.split("."))) >= (1, 4, 0):
            raise ValueError("Publishing 1.4.0 or later requires windows_run_id")
        return {}
    if not re.fullmatch(r"[1-9][0-9]*", run_id):
        raise ValueError("Expected a numeric Windows Beta run ID")
    run = _api(f"runs/{run_id}")
    if (run["id"] != int(run_id) or run["name"] != "Windows Beta"
            or run["path"] != ".github/workflows/windows-beta.yml"
            or run["status"] != "completed" or run["conclusion"] != "success"
            or run["event"] not in {"push", "workflow_dispatch"} or run["head_sha"] != commit):
        raise ValueError("Expected a successful Windows Beta run on the release commit")
    jobs = _api(f"runs/{run_id}/jobs?per_page=100")["jobs"]
    passed = {job["name"] for job in jobs if job["conclusion"] == "success"}
    if missing := REQUIRED_JOBS - passed:
        raise ValueError(f"Missing successful Windows jobs: {sorted(missing)}")
    artifacts = _api(f"runs/{run_id}/artifacts?per_page=100")["artifacts"]
    matches = [a for a in artifacts if a["name"] == "eRechnung-Windows-x64-Beta"]
    if len(matches) != 1 or matches[0]["expired"] or matches[0]["workflow_run"]["id"] != run["id"]:
        raise ValueError("Expected exactly one unexpired Windows Beta artifact from this run")
    digests = _file_digests(matches[0], version)
    for name, digest in digests.items():
        if [asset.get("digest") for asset in assets if asset["name"] == name] != [digest]:
            raise ValueError(f"Release file does not match the tested Windows artifact: {name}")
    return digests
