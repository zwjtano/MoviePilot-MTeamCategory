"""只打包运行必需文件，避免无关文件进入发布包。"""
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

root = Path(__file__).resolve().parent
catalog = json.loads((root / "package.v3.json").read_text("utf-8"))
flow = root / "plugins.v3/mteamflow"
sources = ["__init__.py", "catalog.py", "models.py", "preview.py", "scope.py", "LICENSE",
           "README.md", "package.json", "package-lock.json", "vite.config.js", "index.html", "dist/index.html"]
for pattern in ("src/*.js", "src/components/*.vue", "dist/assets/*.js", "dist/assets/*.css"):
    sources.extend(sorted(p.relative_to(flow).as_posix() for p in flow.glob(pattern)))
assert "dist/assets/remoteEntry.js" in sources
for plugin, files in {
        "MTeamCategory": ("__init__.py", "rules.py", "source.py", "README.md"),
        "MTeamFlow": sources,
}.items():
    version = catalog[plugin]["version"]
    folder = root / "plugins.v3" / plugin.lower()
    out = root / "dist" / f"{folder.name}_v{version}.zip"
    out.parent.mkdir(exist_ok=True)
    with ZipFile(out, "w") as z:
        for name in files:
            raw = (folder / name).read_bytes()
            if name.endswith(".py"):
                compile(raw, name, "exec")
            info = ZipInfo(f"{folder.name}/{name}", (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, raw, compress_type=ZIP_DEFLATED)
    with ZipFile(out) as z:
        assert z.testzip() is None
    print(out.name, out.stat().st_size)
