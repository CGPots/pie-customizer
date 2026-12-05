"""Build the offline icon bundle from Blender's GPL-licensed SVG sources.

Usage: python3 tools/build_radial_icons.py CACHE_DIR NODE SHARP_MODULE
Requires Node and sharp only at build time; the add-on uses Blender and stdlib.
The archive includes original SVG sources alongside 64 px RGBA renderings.
"""
import concurrent.futures
import json
from pathlib import Path
import subprocess
import sys
import urllib.request
import zipfile

REF = "v4.5.0"
BASE = f"https://api.github.com/repos/blender/blender/contents/release/datafiles/icons_svg?ref={REF}"
ROOT = Path(__file__).resolve().parents[1]


def main():
    cache, node, sharp = sys.argv[1:]
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(BASE, timeout=60) as response:
        entries = json.load(response)

    def download(entry):
        path = cache / entry["name"]
        if not path.exists():
            with urllib.request.urlopen(entry["download_url"], timeout=60) as response:
                path.write_bytes(response.read())

    entries = [entry for entry in entries if entry["name"].endswith(".svg")]
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(download, entries))
    subprocess.run([node, "-e", """
const fs = require('fs'), path = require('path'), sharp = require(process.argv[2]);
(async () => {
 for (const name of fs.readdirSync(process.argv[1]).filter(n => n.endsWith('.svg'))) {
  const data = await sharp(path.join(process.argv[1], name))
   .resize(64, 64, {fit:'contain', background:'#00000000'})
   .ensureAlpha().raw().toBuffer();
  fs.writeFileSync(path.join(process.argv[1], name.replace('.svg', '.rgba')), data);
 }
})().catch(e => { console.error(e); process.exit(1); });
""", str(cache), sharp], check=True)
    output = ROOT / "pie_customizer" / "icons" / "blender_icons.bin"
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for entry in sorted(entries, key=lambda item: item["name"]):
            for suffix in (".svg", ".rgba"):
                name = Path(entry["name"]).with_suffix(suffix).name
                info = zipfile.ZipInfo(name, date_time=(2025, 7, 15, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, (cache / name).read_bytes())
    print(f"Built {len(entries)} icons: {output} ({output.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
