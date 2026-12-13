"""Build publishable runtime ZIPs and print manifest records.

The initial installer never runs this script. Run it on a release machine after
the local runtime has been verified, upload the generated ZIPs to a release,
then copy the printed URL/SHA-256/size values into runtime_manifest.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import site
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def zip_tree(source: Path, output: Path, arc_root: str) -> None:
    if not source.is_dir():
        raise SystemExit(f"Missing runtime source: {source}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=6) as archive:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                archive.write(path, f"{arc_root}/{path.relative_to(source).as_posix()}")


def locate_package(name: str) -> Path:
    for base in site.getsitepackages() + [site.getusersitepackages()]:
        path = Path(base) / name
        if path.is_dir():
            return path
    raise SystemExit(f"Python package not found: {name}")


def face_tree(output: Path, packages: tuple[str, ...], include_model: bool) -> None:
    stage = Path(tempfile.mkdtemp(prefix="supervideo_face_"))
    try:
        for package in packages:
            shutil.copytree(locate_package(package), stage / "face" / package)
        if include_model:
            weight = ROOT / "weights" / "GFPGANv1.4.pth"
            if not weight.is_file():
                raise SystemExit(f"Missing face model: {weight}")
            (stage / "face" / "weights").mkdir(parents=True, exist_ok=True)
            shutil.copy2(weight, stage / "face" / "weights" / weight.name)
        zip_tree(stage / "face", output, "face")
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def record(component_id: str, path: Path, url: str) -> dict:
    return {"id": component_id, "url": url, "sha256": sha256(path),
            "size": path.stat().st_size}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "runtime_dist")
    parser.add_argument("--base-url", required=True,
                        help="Public URL prefix for uploaded ZIP files")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    specs = [
        ("ffmpeg", ROOT / "tools" / "ffmpeg", "ffmpeg.zip"),
        ("realesrgan", ROOT / "tools" / "realesrgan", "realesrgan.zip"),
        ("rife", ROOT / "tools" / "rife", "rife.zip"),
    ]
    records = []
    for component_id, source, filename in specs:
        archive = out / filename
        zip_tree(source, archive, component_id)
        records.append(record(component_id, archive, f"{args.base_url.rstrip('/')}/{filename}"))
    pytorch_archive = out / "pytorch.zip"
    face_tree(pytorch_archive, ("torch", "torchvision", "numpy", "filelock",
                                "typing_extensions", "sympy", "networkx", "jinja2",
                                "fsspec", "markupsafe", "mpmath"), False)
    records.append(record("pytorch", pytorch_archive,
                          f"{args.base_url.rstrip('/')}/{pytorch_archive.name}"))
    gfpgan_archive = out / "gfpgan.zip"
    face_tree(gfpgan_archive, ("basicsr", "facexlib", "gfpgan", "cv2", "scipy",
                               "lmdb", "filterpy", "numba", "llvmlite", "yaml",
                               "addict", "future", "yapf", "tqdm", "PIL",
                               "requests", "urllib3", "certifi", "charset_normalizer",
                               "idna"), True)
    records.append(record("gfpgan", gfpgan_archive,
                          f"{args.base_url.rstrip('/')}/{gfpgan_archive.name}"))
    print(json.dumps({"artifacts": records}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
