# -*- coding: utf-8 -*-
"""Manifest-based installer for optional SuperVideo runtime components."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import time
import tarfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .paths import IS_FROZEN, runtime_root

MANIFEST_FILE = (Path(sys.executable).parent / "_internal" / "runtime_manifest.json"
                 if getattr(sys, "frozen", False)
                 else Path(__file__).resolve().parents[1] / "runtime_manifest.json")


@dataclass(frozen=True)
class ArtifactSpec:
    url: str
    sha256: str
    size: int
    required: tuple[str, ...] = ()
    flatten: bool = False
    package: str = ""
    path: str = ""


@dataclass(frozen=True)
class ComponentSpec:
    id: str
    title: str
    description: str
    url: str
    sha256: str
    size: int
    marker: str
    target: str
    required: tuple[str, ...]
    artifacts: tuple[ArtifactSpec, ...] = ()
    depends_on: tuple[str, ...] = ()


@dataclass(frozen=True)
class ComponentStatus:
    spec: ComponentSpec
    ready: bool
    detail: str


class ComponentError(RuntimeError):
    pass


def component_specs() -> list[ComponentSpec]:
    try:
        data = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ComponentError(f"Не удалось прочитать манифест компонентов: {exc}") from exc
    result: list[ComponentSpec] = []
    for item in data.get("components", []):
        artifacts = tuple(ArtifactSpec(
            url=artifact.get("url", ""),
            sha256=artifact.get("sha256", "").lower(),
            size=int(artifact.get("size", 0)),
            required=tuple(artifact.get("required", [])),
            flatten=bool(artifact.get("flatten", False)),
            package=artifact.get("package", ""),
            path=artifact.get("path", ""),
        ) for artifact in item.get("artifacts", []))
        url = item.get("url", "")
        sha256 = item.get("sha256", "").lower()
        size = int(item.get("size", 0))
        if artifacts:
            url = url or artifacts[0].url
            sha256 = sha256 or artifacts[0].sha256
            size = size or sum(artifact.size for artifact in artifacts)
        if not artifacts and url:
            artifacts = (ArtifactSpec(
                url=url, sha256=sha256, size=size,
                required=tuple(item.get("required", [])),
            ),)
        result.append(ComponentSpec(
            id=item["id"], title=item["title"],
            description=item.get("description", ""), url=url, sha256=sha256,
            size=size, marker=item["marker"], target=item["target"],
            required=tuple(item.get("required", [])), artifacts=artifacts,
            depends_on=tuple(item.get("depends_on", [])),
        ))
    return result


def _target(spec: ComponentSpec) -> Path:
    return runtime_root() / spec.target


def status(spec: ComponentSpec) -> ComponentStatus:
    target = _target(spec)
    missing = [part for part in spec.required if not (target / part).exists()]
    if spec.target == "face" and not IS_FROZEN:
        # В девелоперском режиме PyTorch/GFPGAN стоят в .venv проекта, а не в
        # runtime\face — проверяем их импортом, а не наличием файлов.
        missing = []
    if not missing:
        if spec.id == "pytorch":
            from .faces import pytorch_status
            ready, detail = pytorch_status()
            return ComponentStatus(spec, ready, detail)
        if spec.id == "gfpgan":
            from .faces import runtime_status
            ready, detail = runtime_status()
            return ComponentStatus(spec, ready, detail)
        return ComponentStatus(spec, True, "Установлен")
    if not spec.artifacts:
        return ComponentStatus(spec, False, "Архив runtime ещё не опубликован")
    if any(not artifact.url for artifact in spec.artifacts):
        return ComponentStatus(spec, False, "Для runtime не задан URL архива")
    if any(not artifact.sha256 for artifact in spec.artifacts):
        return ComponentStatus(spec, False, "Ожидает SHA-256 в манифесте")
    return ComponentStatus(spec, False, "Не установлен")


def statuses() -> list[ComponentStatus]:
    return [status(spec) for spec in component_specs()]


def _sha256(path: Path, progress: Callable[[int, int], None] | None = None) -> str:
    digest = hashlib.sha256()
    total = path.stat().st_size
    done = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    return digest.hexdigest()


def _download(artifact: ArtifactSpec, title: str, destination: Path,
              progress: Callable[[int, int], None] | None = None) -> None:
    if not artifact.url:
        raise ComponentError(
            f"Для компонента «{title}» ещё не задан URL runtime-архива.")
    if not artifact.sha256:
        raise ComponentError(
            f"Для компонента «{title}» не задан SHA-256. "
            "Опубликуйте архив и обновите runtime_manifest.json.")
    expected = int(artifact.size or 0)
    last_error: Exception | None = None
    # Пять попыток вместо трёх: PyTorch с CUDA — это почти 3 ГБ, и обрыв на
    # 95% не должен отправлять человека скачивать всё заново. Недокачанный
    # файл сохраняется, следующая попытка продолжает его через HTTP Range.
    for attempt in range(1, 6):
        if expected and destination.is_file():
            have = destination.stat().st_size
            if have > expected:
                destination.unlink(missing_ok=True)
        have = destination.stat().st_size if destination.is_file() else 0
        if not (expected and have == expected):
            headers = {"User-Agent": "SuperVideo/1.0"}
            if have:
                headers["Range"] = f"bytes={have}-"
            request = urllib.request.Request(artifact.url, headers=headers)
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    partial = have > 0 and response.status == 206
                    mode = "ab" if partial else "wb"
                    start = have if partial else 0
                    length = int(response.headers.get("Content-Length") or 0)
                    total = (start + length) if partial else (length or expected)
                    done = start
                    with destination.open(mode) as out:
                        while chunk := response.read(1024 * 1024):
                            out.write(chunk)
                            done += len(chunk)
                            if progress:
                                progress(done, total)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if attempt < 5:
                    time.sleep(min(attempt * 3, 10))
                continue
            if expected and destination.stat().st_size != expected:
                last_error = ComponentError(
                    f"получено {destination.stat().st_size} из {expected} байт")
                continue
        actual = _sha256(destination, progress)
        if actual == artifact.sha256:
            return
        last_error = ComponentError(
            f"контрольная сумма не совпала (ожидалась {artifact.sha256}, "
            f"получена {actual})")
        destination.unlink(missing_ok=True)
    raise ComponentError(
        f"Не удалось скачать «{title}» после 5 попыток: {last_error}. "
        "Проверьте интернет и повторите установку компонентов — "
        "скачивание продолжится с места обрыва.") from last_error


def _archive_root(stage: Path, required: tuple[str, ...]) -> Path:
    roots: list[Path] = []
    for relative in required:
        rel = Path(relative)
        matches = [p for p in stage.rglob(rel.name)
                   if p.as_posix().endswith(rel.as_posix())]
        if not matches:
            raise ComponentError(f"В архиве runtime нет {relative}.")
        candidate = matches[0]
        for _ in range(len(rel.parts)):
            candidate = candidate.parent
        roots.append(candidate)
    root = roots[0]
    if any(candidate != root for candidate in roots[1:]):
        raise ComponentError(
            "Архив runtime имеет неожиданную структуру: "
            "required-файлы лежат в разных корнях.")
    return root


def _extract_zip(zip_path: Path, destination: Path) -> None:
    """Распаковать архив без path traversal через ``../`` или абсолютные пути."""
    with zipfile.ZipFile(zip_path) as zf:
        base = destination.resolve()
        for member in zf.infolist():
            mode = (member.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise ComponentError("Архив содержит символическую ссылку.")
            target = (destination / member.filename).resolve()
            if target != base and base not in target.parents:
                raise ComponentError("Архив содержит небезопасный путь.")
        zf.extractall(destination)


def _extract_archive(archive: Path, destination: Path) -> None:
    if zipfile.is_zipfile(archive):
        _extract_zip(archive, destination)
        return
    if tarfile.is_tarfile(archive):
        base = destination.resolve()
        with tarfile.open(archive) as tf:
            for member in tf.getmembers():
                if member.issym() or member.islnk():
                    raise ComponentError("Архив содержит символическую ссылку.")
                target = (destination / member.name).resolve()
                if target != base and base not in target.parents:
                    raise ComponentError("Архив содержит небезопасный путь.")
            tf.extractall(destination)
        return
    raise ComponentError("Файл runtime имеет неподдерживаемый формат архива.")


def _copy_artifact(extracted: Path, stage: Path, artifact: ArtifactSpec,
                   fallback_required: tuple[str, ...], title: str) -> None:
    if artifact.path:
        target = stage / artifact.path
        target.parent.mkdir(parents=True, exist_ok=True)
        source = extracted if extracted.is_file() else None
        if source is None:
            files = [p for p in extracted.rglob("*") if p.is_file()]
            if len(files) != 1:
                raise ComponentError(f"Архив «{title}» должен содержать один файл.")
            source = files[0]
        shutil.copy2(source, target)
        return
    if artifact.flatten:
        source = extracted
    elif artifact.package:
        matches = [p for p in extracted.rglob("__init__.py")
                   if p.parent.name == artifact.package]
        module_matches = list(extracted.rglob(f"{artifact.package}.py"))
        if not matches and not module_matches:
            raise ComponentError(
                f"В архиве «{title}» нет пакета {artifact.package}.")
        if not matches:
            # Some pure-Python wheels, notably typing-extensions, expose a
            # single top-level module instead of a package directory.
            shutil.copytree(extracted, stage, dirs_exist_ok=True)
            return
        package_dir = matches[0].parent
        if package_dir.parent == extracted:
            # A wheel has package and native-library directories side by side.
            source = extracted
            shutil.copytree(source, stage, dirs_exist_ok=True)
        else:
            # Source distributions wrap the import package in a project folder.
            shutil.copytree(package_dir, stage / artifact.package,
                            dirs_exist_ok=True)
        return
    else:
        source = _archive_root(
            extracted, artifact.required or fallback_required)
    if not source.is_dir():
        raise ComponentError(f"Архив «{title}» не содержит каталога runtime.")
    shutil.copytree(source, stage, dirs_exist_ok=True)


def _write_compatibility_files(spec: ComponentSpec, stage: Path) -> None:
    """Add small compatibility shims required by the pinned face stack."""
    if spec.id != "gfpgan":
        return
    # BasicSR 1.4.2 imports this module name, which was removed from newer
    # torchvision releases.  The implementation still exists under the
    # private name and has the same functions used by BasicSR.
    shim = stage / "torchvision" / "transforms" / "functional_tensor.py"
    if not shim.exists():
        shim.parent.mkdir(parents=True, exist_ok=True)
        shim.write_text(
            "from ._functional_tensor import *\n",
            encoding="ascii",
        )


def _replace_file(source: Path, destination: Path, backup_dir: Path) -> None:
    """Заменить файл, даже если Windows держит его загруженным.

    Загруженную DLL нельзя перезаписать (WinError 32), но можно переименовать:
    процесс продолжает работать со старой копией, а новый файл встаёт на место
    и подхватится при следующем запуске. Старые копии убирает cleanup_stale().
    """
    try:
        shutil.copy2(source, destination)
        return
    except PermissionError:
        pass
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / f"{int(time.time() * 1000)}_{destination.name}"
    destination.replace(backup)
    shutil.copy2(source, destination)


def _publish_runtime(stage: Path, target: Path) -> None:
    """Merge staged files without renaming a runtime used by this process.

    PyTorch DLLs can be loaded by the component status checks before GFPGAN is
    installed. Windows then refuses to rename the shared ``face`` directory.
    Existing identical files need no work; new files are copied in place and
    changed files are replaced individually when Windows allows it.
    """
    target.mkdir(parents=True, exist_ok=True)
    backup_dir = runtime_root() / ".stale"
    for source in stage.rglob("*"):
        relative = source.relative_to(stage)
        destination = target / relative
        if source.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
            continue
        if destination.is_file() and destination.stat().st_size == source.stat().st_size:
            try:
                if _sha256(destination) == _sha256(source):
                    continue
            except OSError:
                pass
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            _replace_file(source, destination, backup_dir)
        except OSError as exc:
            raise ComponentError(
                "Не удалось обновить файлы runtime: "
                f"{destination} ({exc}). Закройте SuperVideo и запустите "
                "установку компонентов снова.") from exc


def cleanup_stale(max_age: float = 2 * 3600) -> list[str]:
    """Убрать осколки прерванных установок (supervideo_* в корне runtime).

    Каждая установка распаковывает архив в собственный каталог. Если установку
    закрыли или она упала, каталог остаётся и занимает гигабайты.
    """
    root = runtime_root()
    removed: list[str] = []
    if not root.is_dir():
        return removed
    stale = root / ".stale"
    if stale.is_dir():
        shutil.rmtree(stale, ignore_errors=True)
        removed.append(".stale")
    now = time.time()
    for path in root.glob("supervideo_*"):
        try:
            if not path.is_dir() or now - path.stat().st_mtime < max_age:
                continue
        except OSError:
            continue
        shutil.rmtree(path, ignore_errors=True)
        removed.append(path.name)
    # Недокачанные архивы нужны для продолжения загрузки, но бесконечно
    # копить их нельзя: PyTorch — это почти 3 ГБ.
    downloads = root / ".downloads"
    if downloads.is_dir():
        for part in downloads.glob("*.part"):
            try:
                if now - part.stat().st_mtime > 7 * 24 * 3600:
                    part.unlink(missing_ok=True)
                    removed.append(part.name)
            except OSError:
                continue
    return removed


def install(spec: ComponentSpec, progress: Callable[[int, int], None] | None = None) -> None:
    root = runtime_root()
    root.mkdir(parents=True, exist_ok=True)
    downloads = root / ".downloads"
    downloads.mkdir(exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=f"supervideo_{spec.id}_", dir=str(root)))
    try:
        if not spec.artifacts:
            raise ComponentError(
                f"Для компонента «{spec.title}» не опубликован runtime-архив.")
        target = _target(spec)
        # PyTorch and GFPGAN share ``face``.  Seed staging with the existing
        # runtime so installing one component never removes the other.
        if target.is_dir():
            shutil.copytree(target, stage, dirs_exist_ok=True)
        for index, artifact in enumerate(spec.artifacts):
            archive = downloads / f"{spec.id}-{index}.part"
            finished = False
            try:
                _download(artifact, spec.title, archive, progress)
                if artifact.path:
                    _copy_artifact(archive, stage, artifact, spec.required,
                                   spec.title)
                else:
                    extracted = Path(tempfile.mkdtemp(
                        prefix=f"supervideo_{spec.id}_{index}_", dir=str(root)))
                    try:
                        _extract_archive(archive, extracted)
                        _copy_artifact(extracted, stage, artifact, spec.required,
                                       spec.title)
                    finally:
                        shutil.rmtree(extracted, ignore_errors=True)
                finished = True
            except (OSError, zipfile.BadZipFile, tarfile.TarError) as exc:
                raise ComponentError(
                    f"Архив «{spec.title}» повреждён: {exc}") from exc
            finally:
                if finished:
                    archive.unlink(missing_ok=True)
        _write_compatibility_files(spec, stage)
        _publish_runtime(stage, target)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def install_many(ids: list[str], progress: Callable[[str, int, int], None] | None = None) -> None:
    wanted = {spec.id: spec for spec in component_specs()}
    visiting: set[str] = set()
    installed: set[str] = set()

    def install_one(component_id: str) -> None:
        spec = wanted.get(component_id)
        if spec is None:
            raise ComponentError(f"Неизвестный компонент: {component_id}")
        if component_id in installed:
            return
        if status(spec).ready:
            installed.add(component_id)
            return
        if component_id in visiting:
            raise ComponentError(f"Циклическая зависимость компонента: {component_id}")
        visiting.add(component_id)
        for dependency in spec.depends_on:
            install_one(dependency)
        install(spec, lambda done, total, cid=component_id:
                progress(cid, done, total) if progress else None)
        visiting.remove(component_id)
        installed.add(component_id)

    for component_id in ids:
        install_one(component_id)
    from .paths import clear_tools_cache
    clear_tools_cache()
