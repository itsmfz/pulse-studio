"""Bundle Pulse Studio for local use on Windows x64."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
ICON = ROOT / "Pulse" / "pulse.ico"


def build():
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise SystemExit("Use a 64-bit Windows Python installation.")
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    if not compiler.is_file():
        raise SystemExit("Install the x64 .NET Framework 4.x compiler to build Setup.")

    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    output = dist / "Pulse-Setup-1.0.exe"
    # A fresh staging directory keeps local sessions and previous builds out.
    with TemporaryDirectory(prefix="pulse-build-") as tmp:
        stage = Path(tmp)
        subprocess.run([
            sys.executable, "-m", "PyInstaller", "--onedir", "--windowed",
            "--noupx", "--name", "Pulse", "--icon", str(ICON),
            "--specpath", tmp, "--workpath", str(stage / "build"),
            "--distpath", tmp, "--exclude-module", "PySide6.QtQml",
            "--exclude-module", "PySide6.QtQuick", "--exclude-module",
            "PySide6.QtWebEngineCore", str(ROOT / "Pulse/studio.py"),
        ], check=True, cwd=ROOT)
        app = stage / "Pulse"
        payload = stage / "bundle.zip"
        with ZipFile(payload, "w", ZIP_DEFLATED, compresslevel=4) as archive:
            for path in sorted(app.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(app).as_posix())
        setup = stage / output.name
        subprocess.run([
            str(compiler), "/nologo", "/target:winexe", "/platform:x64",
            "/optimize+", f"/win32icon:{ICON}", "/reference:System.IO.Compression.dll",
            "/reference:System.IO.Compression.FileSystem.dll",
            f"/resource:{payload},PulsePayload", f"/out:{setup}",
            str(ROOT / "Pulse/Setup.cs"),
        ], check=True)
        test = stage / "extracted"
        subprocess.run([str(setup), "--extract", str(test)], check=True)
        for path in app.rglob("*"):
            if path.is_file() and (test / path.relative_to(app)).read_bytes() != path.read_bytes():
                raise RuntimeError(f"Installer verification failed for {path.name}")
        os.replace(setup, output)
    print(f"Verified installer: {output}")


if __name__ == "__main__":
    build()
