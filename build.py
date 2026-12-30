"""只打包运行必需文件，避免无关文件进入发布包。"""
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

root = Path(__file__).resolve().parent
version = json.loads((root / "package.v3.json").read_text("utf-8"))["MTeamCategory"]["version"]
folder = root / "plugins.v3" / "mteamcategory"
out = root / "dist" / f"mteamcategory_v{version}.zip"
out.parent.mkdir(exist_ok=True)
with ZipFile(out, "w") as z:
    for name in ("__init__.py", "rules.py", "source.py", "README.md"):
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
