# -*- coding: utf-8 -*-
"""Download FFmpeg essentials build for Windows."""
import urllib.request
import zipfile
from pathlib import Path
import sys

TOOLS = Path(__file__).parent.parent / "tools"
FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
TARGET = TOOLS / "ffmpeg"

def download_with_progress(url: str, dest: Path):
    """Download file with progress bar."""
    print(f"Downloading {url}...")
    
    def reporthook(count, block_size, total_size):
        percent = int(count * block_size * 100 / total_size)
        sys.stdout.write(f"\r{percent}% ")
        sys.stdout.flush()
    
    urllib.request.urlretrieve(url, dest, reporthook)
    print("\nDownload complete!")

def main():
    TOOLS.mkdir(exist_ok=True)
    
    # Check if already exists
    if (TARGET / "bin" / "ffmpeg.exe").exists():
        print("FFmpeg already exists. Skipping download.")
        return
    
    zip_path = TOOLS / "ffmpeg.zip"
    
    # Download
    try:
        download_with_progress(FFMPEG_URL, zip_path)
    except Exception as e:
        print(f"ERROR: Failed to download FFmpeg: {e}")
        print("\nPlease download manually from:")
        print("https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip")
        print(f"Extract to: {TARGET}")
        sys.exit(1)
    
    # Extract
    print(f"Extracting to {TARGET}...")
    with zipfile.ZipFile(zip_path, 'r') as z:
        # Get the root folder name from archive
        names = z.namelist()
        root_folder = names[0].split('/')[0]
        
        # Extract all
        z.extractall(TOOLS)
        
        # Rename to 'ffmpeg'
        extracted = TOOLS / root_folder
        if extracted.exists() and extracted != TARGET:
            if TARGET.exists():
                import shutil
                shutil.rmtree(TARGET)
            extracted.rename(TARGET)
    
    # Cleanup
    zip_path.unlink()
    
    # Verify
    ffmpeg_exe = TARGET / "bin" / "ffmpeg.exe"
    ffprobe_exe = TARGET / "bin" / "ffprobe.exe"
    
    if ffmpeg_exe.exists() and ffprobe_exe.exists():
        print(f"\nSUCCESS! FFmpeg installed to: {TARGET}")
        print(f"  ffmpeg: {ffmpeg_exe}")
        print(f"  ffprobe: {ffprobe_exe}")
    else:
        print("\nWARNING: FFmpeg files not found after extraction")
        sys.exit(1)

if __name__ == "__main__":
    main()
