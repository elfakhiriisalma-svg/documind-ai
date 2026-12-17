"""Install/repair pinned n8n locally using verified npm registry packages."""

import base64
import hashlib
import io
import json
import shutil
import subprocess
import tarfile
from urllib.request import urlopen

from backend.app.core.config import PROJECT_ROOT


def install():
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js 24 must be available on this terminal's PATH.")
    version = subprocess.check_output([node, "--version"], text=True).strip()
    if version.split(".")[0] != "v24":
        raise RuntimeError(
            f"This pinned development setup was verified with Node 24, found {version}."
        )
    tools = PROJECT_ROOT / "data/n8n-tools"
    npm = tools / "npm-12.2.1/package/bin/npm-cli.js"
    if not npm.is_file():
        with urlopen("https://registry.npmjs.org/npm/12.2.1", timeout=30) as response:
            metadata = json.load(response)
        with urlopen(metadata["dist"]["tarball"], timeout=120) as response:
            archive = response.read()
        digest = "sha512-" + base64.b64encode(hashlib.sha512(archive).digest()).decode()
        if digest != metadata["dist"]["integrity"]:
            raise RuntimeError("Official npm package integrity check failed.")
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as package:
            package.extractall(tools / "npm-12.2.1", filter="data")
    runtime = PROJECT_ROOT / "data/n8n-runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    package_path = runtime / "package.json"
    package = json.loads(package_path.read_text()) if package_path.exists() else {}
    package.setdefault("dependencies", {})["n8n"] = "2.45.7"
    # npm 12 blocks unapproved lifecycle scripts. n8n pins sqlite3 to 5.1.7;
    # approve only this dependency's native binding, never all lifecycle scripts.
    package.setdefault("allowScripts", {}).setdefault("sqlite3", True)
    package_path.write_text(json.dumps(package, indent=2) + "\n", encoding="utf-8")
    subprocess.run(
        [
            node,
            str(npm),
            "install",
            "--prefix",
            str(PROJECT_ROOT / "data/n8n-runtime"),
            "--no-fund",
            "--no-audit",
            "--no-progress",
            "--save-exact",
            "n8n@2.45.7",
        ],
        check=True,
    )
    subprocess.run(
        [node, str(npm), "rebuild", "sqlite3", "--prefix", str(runtime), "--foreground-scripts"],
        check=True,
    )
    subprocess.run(
        [node, "-e", "console.log('SQLite', require('sqlite3').VERSION)"], cwd=runtime, check=True
    )
    subprocess.run(
        [node, str(PROJECT_ROOT / "data/n8n-runtime/node_modules/n8n/bin/n8n"), "--version"],
        check=True,
    )
    print("Local installation completed. No global install or persistent PATH change was made.")


if __name__ == "__main__":
    install()
