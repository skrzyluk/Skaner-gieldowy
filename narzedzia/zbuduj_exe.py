"""Buduje „Skaner giełdowy.exe” z narzedzia/uruchom.cs i static/ikona.ico kompilatorem C# z Windows (.NET Framework 4)."""
import os
import subprocess
from pathlib import Path

KATALOG = Path(__file__).resolve().parent.parent
CSC = Path(os.environ["WINDIR"]) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"

subprocess.run([CSC, "/nologo", "/target:winexe", "/optimize", "/codepage:65001", "/r:System.Windows.Forms.dll",
                r"/win32icon:static\ikona.ico", "/out:Skaner giełdowy.exe", r"narzedzia\uruchom.cs"], cwd=KATALOG, check=True)
