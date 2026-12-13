"""Проверка собранного PyInstaller-пакета и короткий запуск GUI."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path


def fail(message: str) -> None:
    print(f"ОШИБКА: {message}")
    raise SystemExit(1)


def main() -> int:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path("dist/SuperVideo").resolve()
    exe = root / "SuperVideo.exe"
    required = [exe, root / "_internal" / "runtime_manifest.json"]
    required_dirs = []
    missing = [str(path.relative_to(root)) for path in required if not path.is_file()]
    missing_dirs = [str(path.relative_to(root)) for path in required_dirs if not path.is_dir()]
    if missing or missing_dirs:
        details = missing + [f"{path} (каталог)" for path in missing_dirs]
        fail("в пакете отсутствуют: " + ", ".join(details))

    # These modules are imported dynamically by the external PyTorch runtime.
    # They must be present in the frozen PYZ even though torch itself is not
    # bundled into the shell package.
    archive_viewer = Path(sys.executable).with_name("pyi-archive_viewer.exe")
    if not archive_viewer.is_file():
        fail(f"не найден инструмент проверки PYZ: {archive_viewer}")
    archive_listing = subprocess.run(
        [str(archive_viewer), str(exe), "-r"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if archive_listing.returncode != 0:
        fail("не удалось проверить содержимое PYZ: " +
             (archive_listing.stderr.strip() or archive_listing.stdout.strip()))
    archive_text = archive_listing.stdout
    for module in ("timeit", "ctypes.wintypes", "pickletools"):
        if f"'{module}'" not in archive_text:
            fail(f"в PYZ отсутствует обязательный модуль {module}")

    print(f"Пакет найден: {root}")
    process = subprocess.Popen([str(exe)], cwd=str(root), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(8)
        if process.poll() is not None:
            fail(f"SuperVideo завершился сразу с кодом {process.returncode}")
        print("GUI smoke-тест пройден: приложение работает")
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
