# USB camera recording

Run `python main.py` with OpenCV, PyQt5 and cryptography installed. The license
is checked before the camera window opens. Configuration is read relative to
the application directory (or the executable directory in a packaged build).

## Build a Windows executable

Install `cx_Freeze` in the same Python environment as OpenCV, PyQt5 and
cryptography, then run:

```powershell
python setup.py build_exe --build-exe build\USBCamera
```

Run `build\USBCamera\USBCamera.exe`. Distribute the entire
`build\USBCamera` directory, not just the executable. The build copies the
camera configuration, license, public key and icon next to the executable; the
private key is not included. The license must be valid for the target
computer. The output, log and error
directories are created at runtime according to the configuration.

Edit `config/config_camera.json`:

- Add or remove `camera_<number>` objects to match the USB cameras connected.
  Set `cam_index` to the nonnegative integer device index used by OpenCV, such
  as `{"cam_index": 0}`. Each camera must use a different index. The index can
  include built-in webcams and can change when devices are connected or
  disconnected. Cameras not found are retried automatically.
- `until_duration`: local end date and time in `DD:MM:YYYY HH:MM:SS` format.
  Recording stops at this time; live streams continue until the window closes.
  If the date is already past, a warning is shown and only live streams are
  displayed.
- `every_time`: recording segment length, for example `60 minutes`. A
  disconnect or resolution change also closes that camera's current segment;
  other connected cameras continue recording independently.
- `resolution`: output `[width, height]` in pixels, for example `[1920, 1080]`.
  Both values must be positive even integers to prevent the AVI encoder from
  truncating dimensions. Frames are resized for the recording and live preview;
  this does not change the camera's source resolution. A different aspect
  ratio stretches the image. Omit the field to retain the source resolution.
- `output_directory`, `log_directory`, and `error_directory` may be absolute
  paths or paths relative to the application directory. They are created if
  missing.
- `name_format` must include `{camera_index}` and `{timestamp}`. The timestamp
  is the segment start time with microsecond precision. `.avi` is added if
  omitted.

AVI files use the MJPG codec. The camera-reported FPS is used, or 25 FPS if
unavailable; variable-frame-rate or interrupted streams may therefore not
replay at exactly real-time speed. Messages are written to `camera.logs` in the
log directory, and errors are also written to `error.logs` in the error
directory. A disconnected camera is retried automatically.
"# USB-camera-getting-images" 
