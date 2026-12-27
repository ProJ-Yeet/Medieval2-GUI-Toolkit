"""The toolkit's own window and its installer, out of a release that is built already.

    python dev/release/build_release.py --version v2.6.0
    python dev/release/build_installer.py --version v2.6.0
    python dev/release/build_installer.py --shell-only OUT   # the window alone, into a folder

The window (``shell/M2GuiKit.cs``) is compiled with the C# compiler that is part of
Windows. What it needs beside it is Microsoft's WebView2, three signed files out of
their NuGet package. The installer is made by Inno Setup, unpacked beside the build
cache and not installed. Both downloads are held to the checksum written here.

Laid down: ``M2 GUI-Kit.exe`` with those files, and the release as it is in the zip in
``toolkit/`` under it. The toolkit's updater replaces what is in ``toolkit/`` and never
reaches the program that is running.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "dist"
CACHE = ROOT / ".cache" / "build"
SHELL = ROOT / "shell"
EXE = "M2 GUI-Kit.exe"
CSC = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"

WEBVIEW2 = ("https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.4443.33/microsoft.web.webview2.1.0.4443.33.nupkg",
            "a570cb0767db31c525040c4f889aa32cedbd71ff92d5fc2e0e98b85f9530d44b")
WEBVIEW2_FILES = {"lib/net462/Microsoft.Web.WebView2.Core.dll": "Microsoft.Web.WebView2.Core.dll",
                  "lib/net462/Microsoft.Web.WebView2.WinForms.dll": "Microsoft.Web.WebView2.WinForms.dll",
                  "runtimes/win-x64/native/WebView2Loader.dll": "WebView2Loader.dll",
                  "LICENSE.txt": "WebView2 LICENSE.txt"}
INNO = ("https://github.com/jrsoftware/issrc/releases/download/is-7_1_1/innosetup-7.1.1-x64.exe",
        "8a5a6711c3766a6e5fb74f280ba0e3551e719ce94538d901fdbd1f8f9920b3f0")
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def fetch(url: str, sha256: str) -> Path:
    """A download out of the cache, or into it, and never one that is not the one meant."""
    CACHE.mkdir(parents=True, exist_ok=True)
    dest = CACHE / url.rsplit("/", 1)[-1]
    if not dest.is_file():
        print(f"downloading {url}")
        tmp = dest.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as fh:
            shutil.copyfileobj(r, fh)
        tmp.replace(dest)
    got = hashlib.sha256(dest.read_bytes()).hexdigest()
    if got != sha256:
        raise SystemExit(f"{dest} is not the file this build was written for: {got}")
    return dest


def build_shell(out: Path) -> Path:
    """The window's program and what it needs, in ``out``."""
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(fetch(*WEBVIEW2)) as z:
        for name, to in WEBVIEW2_FILES.items():
            (out / to).write_bytes(z.read(name))
    refs = [f"/r:{out / n}" for n in WEBVIEW2_FILES.values() if ".Web." in n]
    r = subprocess.run([str(CSC), "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/warn:4", "/warnaserror+",
                        f"/win32icon:{ROOT / 'web/img/guitoolkit.ico'}", f"/win32manifest:{SHELL / 'app.manifest'}",
                        f"/out:{out / EXE}", *refs, "/r:System.dll", "/r:System.Core.dll", "/r:System.Drawing.dll",
                        "/r:System.Windows.Forms.dll", str(SHELL / "M2GuiKit.cs")],
                       capture_output=True, text=True, creationflags=HIDDEN)
    if r.returncode:
        raise SystemExit(r.stdout + r.stderr)
    print(f"window: {(out / EXE).stat().st_size:,} bytes")
    return out / EXE


def inno() -> Path:
    """Inno Setup's compiler, unpacked beside the cache (its own portable mode)."""
    home = CACHE / "inno-7.1.1"
    if not (home / "ISCC.exe").is_file():
        subprocess.run([str(fetch(*INNO)), "/PORTABLE=1", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                        "/CURRENTUSER", f"/DIR={home}"], check=True, creationflags=HIDDEN)
    return home / "ISCC.exe"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--version", help="the release to pack, as build_release.py was given it")
    ap.add_argument("--shell-only", type=Path, metavar="OUT")
    a = ap.parse_args(argv)
    if a.shell_only:
        build_shell(a.shell_only)
        return 0
    if not a.version:
        ap.error("--version is needed")
    release = DIST / f"Medieval2-GUI-Toolkit-{a.version}"
    release = next((p for p in (release / "Medieval2-GUI-Toolkit", release) if (p / "release-manifest.json").is_file()), None)
    if release is None:
        raise SystemExit(f"build the release first: python dev/release/build_release.py --version {a.version}")
    window = CACHE / "shell"
    shutil.rmtree(window, ignore_errors=True)
    build_shell(window)
    name = f"M2-GUI-Kit-Setup-{a.version}-experimental"
    r = subprocess.run([str(inno()), "/Qp", f"/DVersion={a.version.lstrip('v')}", f"/DRelease={release}", f"/DWindow={window}",
                        f"/DOut={DIST}", f"/DName={name}", str(SHELL / "setup.iss")], creationflags=HIDDEN)
    if r.returncode:
        return r.returncode
    out = DIST / f"{name}.exe"
    print(f"{out}  {out.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
