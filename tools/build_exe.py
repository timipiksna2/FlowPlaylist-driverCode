"""Make dist\\Melopee\\Melopee.exe, with everything it needs next to it (no Python needed to run it).

    .venv\\Scripts\\python.exe -m pip install pyinstaller
    .venv\\Scripts\\python.exe tools\\build_exe.py [Pepinot.uf2]
"""

import re
import shutil
import sys
import sysconfig
from importlib import metadata
from pathlib import Path

import PyInstaller.__main__
from PyInstaller.utils.win32 import versioninfo as vi

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from melopee import __version__, brand  # noqa: E402
from melopee.logo import ensure_ico  # noqa: E402

work, dist = ROOT / "build", ROOT / "dist"
work.mkdir(exist_ok=True)
ico = ensure_ico(work / "icon.ico")
start = work / "start_app.py"
start.write_text("from melopee.__main__ import main\n\nmain()\n", "utf-8")

nums = tuple([int(n) for n in __version__.split("-")[0].split(".")] + [0])
about = {"CompanyName": brand.NAME, "FileDescription": brand.NAME, "FileVersion": __version__, "InternalName": brand.SLUG,
         "LegalCopyright": "MIT licence", "OriginalFilename": brand.SLUG + ".exe", "ProductName": brand.NAME,
         "ProductVersion": __version__}
version = work / "version.txt"
version.write_text(str(vi.VSVersionInfo(
    ffi=vi.FixedFileInfo(filevers=nums, prodvers=nums),
    kids=[vi.StringFileInfo([vi.StringTable("040904B0", [vi.StringStruct(k, v) for k, v in about.items()])]),
          vi.VarFileInfo([vi.VarStruct("Translation", [0x0409, 1200])])])), "utf-8")

PyInstaller.__main__.run([
    str(start), "--name", brand.SLUG, "--noconfirm", "--clean", "--windowed", "--onedir", "--noupx",
    "--icon", str(ico), "--version-file", str(version), "--paths", str(ROOT),
    "--distpath", str(dist), "--workpath", str(work), "--specpath", str(work),
    "--add-data", f"{ROOT / 'melopee' / 'assets'};melopee/assets",
    "--add-data", f"{ROOT / 'CHANGELOG.md'};.", "--add-data", f"{ROOT / 'ABOUT.md'};.",
    "--collect-data", "customtkinter", "--hidden-import", "pystray._win32",
    "--collect-data", "soundcard", "--log-level", "WARN"])

# licences of everything inside
app = dist / brand.SLUG
to = app / "licenses"
to.mkdir()
shutil.copy2(ROOT / "LICENSE", app / "LICENSE.txt")
shutil.copy2(ROOT / "THIRD_PARTY.md", to / "THIRD_PARTY.md")
shutil.copy2(ROOT / "melopee" / "assets" / "fonts" / "OFL.txt", to / "Lexend.txt")
base = Path(sys.base_prefix)
for name, places in {"Python.txt": [base / "LICENSE.txt"],
                     "Tcl-Tk.txt": sorted(base.glob("tcl/tk*/license.terms"))}.items():
    if places and places[0].exists():
        shutil.copy2(places[0], to / name)
    else:
        print("NO LICENCE FOUND:", name)
wanted, done = [re.split(r"[<>=~!; \[]", line.strip())[0] for line in (ROOT / "requirements.txt").read_text().splitlines()
                if line.strip()], set()
wanted.append("pyinstaller")
while wanted:
    name = re.sub(r"[-_.]+", "-", wanted.pop()).lower()
    if name in done:
        continue
    done.add(name)
    try:
        d = metadata.distribution(name)
    except metadata.PackageNotFoundError:
        continue  # not needed on Windows
    if name != "pyinstaller":  # only its starter is inside, not what it needs itself
        wanted += [re.split(r"[<>=~!; \[(]", r)[0] for r in d.requires or [] if "extra ==" not in r]
    texts = [Path(d.locate_file(f)) for f in d.files or []
             if re.search(r"(licen[cs]e|copying|notice)", f.name, re.I) and f.suffix.lower() not in (".py", ".pyc")]
    texts = [t for t in texts if t.is_file()]
    if texts:
        (to / f"{d.metadata['Name']}.txt").write_text(
            "\n\n".join(f"--- {t.name} ---\n{t.read_text('utf-8', 'replace')}" for t in texts), "utf-8")
    else:
        print("NO LICENCE FOUND:", d.metadata["Name"], d.metadata["License"] or d.metadata["License-Expression"])
if len(sys.argv) > 1:
    shutil.copy2(sys.argv[1], app / Path(sys.argv[1]).name)
name = f"{brand.SLUG}-{__version__}-windows"
shutil.make_archive(str(dist / name), "zip", dist, brand.SLUG)
print("Made", app / (brand.SLUG + ".exe"), "and", dist / (name + ".zip"))
