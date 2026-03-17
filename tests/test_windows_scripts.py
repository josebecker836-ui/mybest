from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess


def test_windows_batch_scripts_use_crlf_line_endings():
    scripts_dir = Path("scripts/windows")
    batch_files = sorted(scripts_dir.glob("*.bat"))

    assert batch_files, "expected Windows helper scripts to exist"

    for script_path in batch_files:
        content = script_path.read_bytes()
        assert b"\r\n" in content, f"{script_path} should use CRLF line endings"
        assert b"\n" not in content.replace(b"\r\n", b""), (
            f"{script_path} contains bare LF line endings"
        )


def test_export_deploy_bundle_script_completes_successfully():
    bundle_root = Path("deploy-bundles")
    before = {path.resolve() for path in bundle_root.glob("bundle-*")} if bundle_root.exists() else set()
    cmd_executable = os.environ.get("ComSpec", r"C:\Windows\System32\cmd.exe")

    completed = subprocess.run(
        [cmd_executable, "/c", "scripts\\windows\\export-deploy-bundle.bat"],
        cwd=Path.cwd(),
        capture_output=True,
        check=False,
    )

    after = {path.resolve() for path in bundle_root.glob("bundle-*")} if bundle_root.exists() else set()
    created = sorted(after - before)

    try:
        assert completed.returncode == 0, completed.stderr.decode("utf-8", errors="ignore")
        assert created, "expected export-deploy-bundle.bat to create a bundle directory"
        bundle_dir = created[-1]
        for required_dir in ["app", "config", "engine", "scripts"]:
            assert (bundle_dir / required_dir).is_dir(), (
                f"expected export bundle to include {required_dir}"
            )
    finally:
        for path in created:
            shutil.rmtree(path, ignore_errors=True)
