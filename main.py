from imports import *


APP_DIR = (
    os.path.dirname(sys.executable)
    if getattr(sys, "frozen", False)
    else os.path.dirname(os.path.abspath(__file__))
)


def load_camera_config(config_path):
    with open(config_path, "r", encoding="utf-8") as file:
        config = json.load(file)
    if not isinstance(config, dict):
        raise ValueError("Konfigurasi kamera harus berupa objek JSON.")

    cameras = []
    camera_indices = set()
    for key, camera in config.items():
        match = re.fullmatch(r"camera_([1-9]\d*)", key)
        if not match:
            continue
        if not isinstance(camera, dict):
            raise ValueError(f"{key} harus berupa objek kamera.")
        cam_index = camera.get("cam_index")
        if type(cam_index) is not int or cam_index < 0:
            raise ValueError(f"{key}: cam_index harus berupa bilangan bulat tidak negatif.")
        if cam_index in camera_indices:
            raise ValueError(f"{key}: cam_index {cam_index} sudah digunakan kamera lain.")
        camera_indices.add(cam_index)
        cameras.append((int(match.group(1)), camera))
    if not cameras:
        raise ValueError("Tidak ada kamera di konfigurasi.")
    cameras.sort(key=lambda item: item[0])

    try:
        until = datetime.strptime(config["until_duration"], "%d:%m:%Y %H:%M:%S")
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("until_duration harus berformat DD:MM:YYYY HH:MM:SS.") from error
    interval = config.get("every_time")
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s+minutes?\s*", interval, re.IGNORECASE) if isinstance(interval, str) else None
    if not match or not math.isfinite(float(match.group(1)) * 60) or float(match.group(1)) <= 0:
        raise ValueError("every_time harus berupa interval positif, misalnya '60 minutes'.")

    name_format = config.get("name_format")
    if not isinstance(name_format, str) or not name_format:
        raise ValueError("name_format harus berupa teks yang tidak kosong.")
    try:
        fields = list(string.Formatter().parse(name_format))
    except ValueError as error:
        raise ValueError("name_format tidak valid.") from error
    names = {field for _, field, _, _ in fields if field is not None}
    if names != {"camera_index", "timestamp"} or any(
        field is not None and (spec or conversion)
        for _, field, spec, conversion in fields
    ):
        raise ValueError("name_format harus menggunakan {camera_index} dan {timestamp} tanpa format tambahan.")
    example_name = name_format.format(camera_index=1, timestamp="20261117_070000_000000")
    if (os.path.basename(example_name) != example_name
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', example_name)
            or example_name.endswith((".", " "))):
        raise ValueError("name_format harus berupa nama file yang valid tanpa direktori.")

    directories = {}
    for key in ("output_directory", "log_directory", "error_directory"):
        value = config.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key} harus berupa direktori yang tidak kosong.")
        directories[key] = os.path.abspath(os.path.join(APP_DIR, value))
    resolution = config.get("resolution")
    if "resolution" in config:
        if (not isinstance(resolution, list) or len(resolution) != 2
                or any(type(value) is not int or value <= 0 or value % 2
                       for value in resolution)):
            raise ValueError("resolution harus berisi [lebar, tinggi] berupa bilangan bulat positif dan genap.")
        resolution = tuple(resolution)
    return cameras, until, float(match.group(1)) * 60, name_format, directories, resolution


def create_logger(directories):
    for directory in directories.values():
        os.makedirs(directory, exist_ok=True)
    logger = logging.getLogger("camera")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    for directory, filename, level in (
        (directories["log_directory"], "camera.logs", logging.INFO),
        (directories["error_directory"], "error.logs", logging.ERROR),
    ):
        handler = RotatingFileHandler(
            os.path.join(directory, filename), maxBytes=10 * 1024 * 1024,
            backupCount=5, encoding="utf-8",
        )
        handler.setLevel(level)
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


class CameraWorker(QThread):
    frame_ready = pyqtSignal(int, QImage)
    status_changed = pyqtSignal(int, str)

    def __init__(self, index, camera, until, interval, name_format, output_dir, logger, resolution=None):
        super().__init__()
        self.index = index
        self.camera = camera
        self.until = until
        self.interval = interval
        self.name_format = name_format
        self.output_dir = output_dir
        self.logger = logger
        self.resolution = resolution
        self.writer = None
        self.segment_started = None
        self.frame_size = None
        self.recording_ended = False
        self.next_writer_attempt = 0

    def report_error(self, message):
        self.logger.error("Camera %s: %s", self.index, message)
        self.status_changed.emit(self.index, message)

    def close_writer(self):
        if self.writer is not None:
            self.writer.release()
            self.writer = None
            self.logger.info("Camera %s: file video ditutup.", self.index)
        self.segment_started = None
        self.frame_size = None

    def save_frame(self, frame, fps, now, clock):
        if now >= self.until:
            self.close_writer()
            if not self.recording_ended:
                self.recording_ended = True
                self.logger.info("Camera %s: batas akhir perekaman tercapai.", self.index)
            return

        size = (frame.shape[1], frame.shape[0])
        if self.writer is not None and (
            clock - self.segment_started >= self.interval or size != self.frame_size
        ):
            self.close_writer()
        if self.writer is None:
            if clock < self.next_writer_attempt:
                return
            timestamp = now.strftime("%Y%m%d_%H%M%S_%f")
            filename = self.name_format.format(camera_index=self.index, timestamp=timestamp)
            if not filename.lower().endswith(".avi"):
                filename += ".avi"
            path = os.path.join(self.output_dir, filename)
            if os.path.exists(path):
                self.next_writer_attempt = clock + 1
                self.report_error("Nama file video sudah ada; perekaman akan dicoba kembali.")
                return
            try:
                writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), fps, size)
            except cv2.error:
                self.next_writer_attempt = clock + 5
                self.report_error("Tidak dapat membuat file video AVI; periksa direktori dan codec MJPG.")
                return
            if not writer.isOpened():
                writer.release()
                self.next_writer_attempt = clock + 5
                self.report_error("Tidak dapat membuat file video AVI; periksa direktori dan codec MJPG.")
                return
            self.writer = writer
            self.segment_started = clock
            self.frame_size = size
            self.logger.info("Camera %s: mulai merekam %s", self.index, path)
        try:
            self.writer.write(frame)
        except cv2.error:
            self.close_writer()
            self.next_writer_attempt = clock + 5
            self.report_error("Gagal menulis frame video; perekaman akan dicoba kembali.")

    def run(self):
        capture = None
        try:
            while not self.isInterruptionRequested():
                if datetime.now() >= self.until:
                    self.close_writer()
                    if not self.recording_ended:
                        self.recording_ended = True
                        self.logger.info("Camera %s: batas akhir perekaman tercapai.", self.index)
                self.status_changed.emit(self.index, "Menghubungkan...")
                try:
                    capture = cv2.VideoCapture(self.camera["cam_index"])
                except cv2.error:
                    self.report_error("Tidak dapat membuka kamera USB; mencoba kembali.")
                    self.pause_before_retry()
                    continue
                if not capture.isOpened():
                    capture.release()
                    capture = None
                    self.report_error("Tidak dapat membuka kamera USB; mencoba kembali.")
                    self.pause_before_retry()
                    continue
                fps = capture.get(cv2.CAP_PROP_FPS)
                if not math.isfinite(fps) or not 0 < fps <= 120:
                    fps = 25.0
                    self.logger.warning("Camera %s: FPS tidak tersedia; menggunakan 25 FPS.", self.index)
                self.logger.info("Camera %s: kamera USB terhubung (%.2f FPS).", self.index, fps)
                self.status_changed.emit(self.index, "Streaming")
                last_display = 0
                while not self.isInterruptionRequested():
                    try:
                        ok, frame = capture.read()
                    except cv2.error:
                        self.report_error("Gagal membaca kamera USB; mencoba kembali.")
                        break
                    if not ok or frame is None:
                        self.report_error("Kamera USB terputus; mencoba kembali.")
                        break
                    if self.resolution is not None and (frame.shape[1], frame.shape[0]) != self.resolution:
                        frame = cv2.resize(frame, self.resolution)
                    clock = time.monotonic()
                    self.save_frame(frame, fps, datetime.now(), clock)
                    if clock - last_display >= 0.1:
                        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        height, width, _ = rgb.shape
                        image = QImage(rgb.data, width, height, rgb.strides[0], QImage.Format_RGB888).copy()
                        self.frame_ready.emit(self.index, image)
                        last_display = clock
                self.close_writer()
                capture.release()
                capture = None
                if not self.isInterruptionRequested():
                    self.pause_before_retry()
        except (cv2.error, OSError, ValueError) as error:
            self.report_error(f"Kesalahan pemrosesan video: {type(error).__name__}.")
        finally:
            self.close_writer()
            if capture is not None:
                capture.release()
            self.logger.info("Camera %s: worker berhenti.", self.index)

    def pause_before_retry(self):
        for _ in range(50):
            if self.isInterruptionRequested():
                return
            self.msleep(100)


class RecordingVideoApps(QMainWindow):
    def __init__(self, cameras, until, interval, name_format, directories, logger, resolution=None):
        super().__init__()
        self.setWindowTitle("Data Acquisition Application - USB Camera")
        self.resize(1920, 1080)
        self.setWindowIcon(QIcon(os.path.join(APP_DIR, "assets", "logo_adaptive.ico")))
        self.labels = {}
        self.workers = []
        layout = QGridLayout()
        columns = max(1, math.ceil(math.sqrt(len(cameras))))
        for position, (index, camera) in enumerate(cameras):
            group = QGroupBox(f"Camera {index}")
            group_layout = QVBoxLayout()
            label = QLabel("Menghubungkan...")
            label.setAlignment(Qt.AlignCenter)
            label.setMinimumSize(160, 90)
            label.setStyleSheet("background-color: black; color: white;")
            group_layout.addWidget(label)
            group.setLayout(group_layout)
            layout.addWidget(group, position // columns, position % columns)
            self.labels[index] = label
            worker = CameraWorker(index, camera, until, interval, name_format,
                                  directories["output_directory"], logger, resolution)
            worker.frame_ready.connect(self.update_frame)
            worker.status_changed.connect(self.update_status)
            self.workers.append(worker)
        central_widget = QWidget()
        central_widget.setLayout(layout)
        self.setCentralWidget(central_widget)
        for worker in self.workers:
            worker.start()

    def update_frame(self, index, image):
        label = self.labels[index]
        pixmap = QPixmap.fromImage(image)
        label.setPixmap(pixmap.scaled(label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def update_status(self, index, status):
        self.labels[index].setText(status)

    def closeEvent(self, event):
        for worker in self.workers:
            worker.requestInterruption()
        for worker in self.workers:
            worker.wait()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    validator = LicenseValidator("licenses/license.lic")
    try:
        validator.validate()
        cameras, until, interval, name_format, directories, resolution = load_camera_config(
            os.path.join(APP_DIR, "config", "config_camera.json")
        )
        if datetime.now() >= until:
            QMessageBox.warning(
                None,
                "Perekaman tidak aktif",
                "until_duration sudah lewat. Kamera tetap ditampilkan, tetapi video tidak direkam. "
                "Perbarui until_duration di konfigurasi untuk mengaktifkan perekaman.",
            )
        logger = create_logger(directories)
        window = RecordingVideoApps(cameras, until, interval, name_format, directories, logger, resolution)
    except (LicenseExpiredError, FileNotFoundError, ValueError, OSError) as error:
        QMessageBox.critical(
            None,
            "Application Error",
            f"{error}\n\nKalo copy program/aplikasi orang bilang boss, kalo nimpa dipikir boss HAHAHAHA !!!",
        )
        sys.exit(1)
    window.show()
    sys.exit(app.exec_())
