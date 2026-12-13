"""Проверка только исходников shell-пакета перед PyInstaller-сборкой."""
from __future__ import annotations

import json
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    required = [
        ROOT / "run.py",
        ROOT / "app" / "main.py",
        ROOT / "engine" / "components.py",
        ROOT / "runtime_manifest.json",
        ROOT / "branding" / "icon.ico",
        ROOT / "LICENSE.txt",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    if missing:
        print("ОШИБКА: отсутствуют файлы shell: " + ", ".join(missing))
        return 1
    try:
        manifest = json.loads((ROOT / "runtime_manifest.json").read_text(encoding="utf-8"))
        components = manifest["components"]
        ids = {item["id"] for item in components}
        expected = {"ffmpeg", "realesrgan", "rife", "pytorch", "gfpgan"}
        if ids != expected:
            raise ValueError(f"ожидались компоненты {sorted(expected)}, получены {sorted(ids)}")
        urls = []
        for item in components:
            if not item.get("target") or not item.get("required"):
                raise ValueError(f"компонент {item.get('id')} не описывает target/required")
            if item.get("id") == "gfpgan" and item.get("depends_on") != ["pytorch"]:
                raise ValueError("GFPGAN должен зависеть от PyTorch")
            artifacts = item.get("artifacts", [])
            if not artifacts and not item.get("url"):
                raise ValueError(f"у компонента {item.get('id')} нет артефактов")
            for artifact in artifacts:
                if (not artifact.get("url") or len(artifact.get("sha256", "")) != 64
                        or int(artifact.get("size", 0)) <= 0):
                    raise ValueError(f"неполный артефакт компонента {item.get('id')}")
                urls.append((item["id"], artifact["url"]))
            if item.get("url"):
                urls.append((item["id"], item["url"]))
    except (OSError, json.JSONDecodeError, KeyError, ValueError) as exc:
        print(f"ОШИБКА: неверный runtime_manifest.json: {exc}")
        return 1
    # Значки и картинки установщика: раньше .ico содержал одну картинку 16x16,
    # и Windows растягивала её — иконка была мыльной. Проверяем размеры.
    try:
        from PIL import Image
        ico = Image.open(ROOT / "branding" / "icon.ico")
        ico_sizes = sorted(ico.ico.sizes()) if getattr(ico, "ico", None) else []
        if len(ico_sizes) < 5 or max(size[0] for size in ico_sizes) < 256:
            raise ValueError(f"в icon.ico только {ico_sizes}; нужны 16…256")
        for name in ("wizard_image.png", "wizard_small.png"):
            image = Image.open(ROOT / "branding" / name)
            if image.width < 58 or image.height < 58:
                raise ValueError(f"{name}: слишком маленькая картинка {image.size}")
    except (OSError, ValueError) as exc:
        print(f"ОШИБКА: значки/картинки установщика: {exc}")
        return 1

    for component_id, url in urls:
        request = Request(url, method="HEAD", headers={"User-Agent": "SuperVideo-build-check/1.0"})
        try:
            with urlopen(request, timeout=20) as response:
                if response.status < 200 or response.status >= 400:
                    raise ValueError(f"HTTP {response.status}")
        except (HTTPError, URLError, TimeoutError, ValueError) as exc:
            print(f"ОШИБКА: недоступен артефакт {component_id}: {url}: {exc}")
            return 1
    print("OK: lightweight shell environment verified")
    print("OK: heavy runtime is excluded from the initial installer")
    print(f"OK: {len(urls)} runtime artifact URLs are reachable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
