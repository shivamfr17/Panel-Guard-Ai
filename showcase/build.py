"""Build one standalone, network-free label demo from pinned local OCR assets."""
import argparse
from base64 import b64encode
from hashlib import sha256
from html import escape
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parent
JS = "4a208f2560a527ea9fc339ba2fdf125c13bca6638c194a149379601a1418d0ed"
CORE = "197b53b6bc42b7270c99b079e438992096d71a2b9b8237c6349491bd22fbd5a0"
ENG = "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"


def checked(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected OCR asset: {path.name}")
    return data


def encoded(data):
    return b64encode(data).decode("ascii")


def build(assets, english, out):
    js = assets / "tesseract.js-6.0.1.tgz"
    core = assets / "tesseract.js-core-6.0.0.tgz"
    checked(js, JS)
    checked(core, CORE)
    with tarfile.open(js) as web, tarfile.open(core) as wasm:
        library = web.extractfile("package/dist/tesseract.min.js").read()
        worker = web.extractfile("package/dist/worker.min.js").read()
        engine = wasm.extractfile("package/tesseract-core-lstm.wasm.js").read()
        licenses = [web.extractfile("package/" + name).read().decode() for name in (
            "LICENSE.md", "dist/worker.min.js.LICENSE.txt", "dist/tesseract.min.js.LICENSE.txt")]
        licenses.append(wasm.extractfile("package/LICENSE").read().decode())
    data = {
        "CODE": (ROOT / "app.js").read_text(encoding="utf-8"),
        "ICON": (ROOT.parent / "desktop/resources/icons/panel-guard.svg").read_text(encoding="utf-8"),
        "IMAGE": encoded((ROOT / "terminal-board.png").read_bytes()),
        "SWAPPED": encoded((ROOT / "swapped.png").read_bytes()),
        "ALIGNED": encoded((ROOT / "aligned.png").read_bytes()),
        "CSV": escape((ROOT / "reference.csv").read_text(encoding="utf-8")),
        "LIBRARY": library.decode().replace("</script", "<\\/script"),
        "WORKER": encoded(engine + b"\n" + worker),
        "LANGUAGE": encoded(checked(english, ENG)),
        "LICENSES": escape("\n".join(licenses)),
    }
    template = (ROOT / "index.html").read_text(encoding="utf-8")
    for key, value in data.items():
        token = "@@" + key + "@@"
        if template.count(token) != 1:
            raise ValueError("Missing or repeated template marker " + key)
        template = template.replace(token, value)
    with out.open("x", encoding="utf-8") as handle:
        handle.write(template)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path)
    parser.add_argument("english", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.assets, args.english, args.output)
