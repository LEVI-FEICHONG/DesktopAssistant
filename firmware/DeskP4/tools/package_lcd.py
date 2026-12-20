"""Bundle the same C++ renderer as the H02 target into a portable offline preview."""
import base64
import os
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
page = (root/"web/lcd.html").read_text(encoding="utf-8")
with tempfile.TemporaryDirectory() as tmp:
    module = Path(tmp)/"lcd.wasm"
    subprocess.run([os.environ.get("ZIG","zig"),"cc","-target","wasm32-freestanding",
                    "-x","c++","-std=c++17","-ffreestanding","-Oz","-fno-exceptions",
                    "-fno-rtti","-nostdlib","-Wl,--no-entry","-Wl,--export-memory",
                    "-Imain","tools/lcd_preview.cpp","main/lcd/view.cpp","-o",str(module)],
                   cwd=root,check=True)
    page = page.replace("__WASM__",base64.b64encode(module.read_bytes()).decode())
license_text=(root/"tools/OFL.txt").read_text(encoding="utf-8")
page=page.replace("__OFL__",license_text.replace("--","—"))
with (root/"H02.html").open("w",encoding="utf-8",newline="\n") as out:
    out.write(page)
