from pathlib import Path

from cx_Freeze import Executable, setup


ROOT = Path(__file__).resolve().parent
include_files = [
    (ROOT / "assets" / "logo_adaptive.ico", Path("assets") / "logo_adaptive.ico"),
    (ROOT / "config" / "config.ini", Path("config") / "config.ini"),
    (ROOT / "config" / "config_camera.json", Path("config") / "config_camera.json"),
    (ROOT / "licenses" / "license.lic", Path("licenses") / "license.lic"),
    (ROOT / "licenses" / "public_key.pem", Path("licenses") / "public_key.pem"),
]

setup(
    name="USB Camera Data Acquisition",
    version="1.0",
    author="Rudiyanto Ganteng Cuy",
    description="Data acquisition application for USB cameras",
    options={
        "build_exe": {
            "include_files": include_files,
            "packages": ["cv2", "numpy", "PyQt5", "cryptography"],
        },
    },
    executables=[
        Executable(
            ROOT / "main.py",
            base="Win32GUI",
            target_name="USBCamera.exe",
            icon=ROOT / "assets" / "logo_adaptive.ico",
        )
    ],
)
