"""
Скачать модели RIFE из официального репозитория
"""
import urllib.request
from pathlib import Path

RIFE_MODELS_BASE = "https://github.com/nihui/rife-ncnn-vulkan/raw/master/models"

# Список файлов для модели rife-v4.6
MODEL_FILES = [
    "rife-v4.6/contextnet.bin",
    "rife-v4.6/contextnet.param",
    "rife-v4.6/fusionnet.bin",
    "rife-v4.6/fusionnet.param",
]

def download_file(url: str, dest: Path):
    """Скачать файл"""
    print(f"Скачиваю {dest.name}...", end=" ", flush=True)
    urllib.request.urlretrieve(url, dest)
    size_mb = dest.stat().st_size / 1024 / 1024
    print(f"OK ({size_mb:.1f} МБ)")

def main():
    root = Path(__file__).parent.parent
    rife_dir = root / "tools" / "rife"
    rife_dir.mkdir(parents=True, exist_ok=True)
    
    print("=" * 60)
    print("СКАЧИВАНИЕ МОДЕЛЕЙ RIFE v4.6")
    print("=" * 60)
    
    for model_file in MODEL_FILES:
        url = f"{RIFE_MODELS_BASE}/{model_file}"
        dest = rife_dir / Path(model_file).name
        
        if dest.exists():
            size_mb = dest.stat().st_size / 1024 / 1024
            print(f"Пропускаю {dest.name} — уже есть ({size_mb:.1f} МБ)")
            continue
        
        try:
            download_file(url, dest)
        except Exception as e:
            print(f"ОШИБКА: {e}")
            return 1
    
    print("=" * 60)
    print("ГОТОВО ✓")
    print("=" * 60)
    return 0

if __name__ == "__main__":
    import sys
    sys.exit(main())
