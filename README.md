# USB camera image capture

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
  Saving stops at this time; live streams continue until the window closes.
  If the date is already past, a warning is shown and only live streams are
  displayed.
- `every_time`: image capture interval, for example `5 seconds` or `60 minutes`.
  Other connected cameras continue saving independently if a camera disconnects.
- `format`: image format, one of `jpg`, `jpeg`, `png`, `bmp`, or `webp`.
- `resolution`: output `[width, height]` in pixels, for example `[1920, 1080]`.
  Both values must be positive even integers. Frames are resized for the saved
  images and live preview;
  this does not change the camera's source resolution. A different aspect
  ratio stretches the image. Omit the field to retain the source resolution.
- `output_directory`, `log_directory`, and `error_directory` may be absolute
  paths or paths relative to the application directory. They are created if
  missing.
- `name_format` must include `{camera_index}` and `{timestamp}`. The timestamp
  is the capture time with microsecond precision. The configured image
  extension is added if omitted.

Messages are written to `camera.logs` in the
log directory, and errors are also written to `error.logs` in the error
directory. A disconnected camera is retried automatically.
"# USB-camera-getting-images" 
