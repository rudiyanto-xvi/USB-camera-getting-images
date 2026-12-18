import json
import logging
import os
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import cv2
import numpy as np
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication

import main


class CameraConfigTests(unittest.TestCase):
    def test_config_uses_all_camera_entries_and_relative_directories(self):
        config = {
            "camera_3": {"cam_index": 2}, "camera_1": {"cam_index": 0},
            "until_duration": "17:11:2026 07:00:00", "every_time": "1 minutes",
            "output_directory": "output", "log_directory": "logs",
            "error_directory": "errors", "name_format": "camera_{camera_index}_{timestamp}.avi",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "config.json")
            with open(path, "w", encoding="utf-8") as file:
                json.dump(config, file)
            with patch.object(main, "APP_DIR", directory):
                cameras, until, interval, name_format, directories, resolution = main.load_camera_config(path)
            self.assertEqual([index for index, _ in cameras], [1, 3])
            self.assertEqual([camera["cam_index"] for _, camera in cameras], [0, 2])
            self.assertEqual(until, datetime(2026, 11, 17, 7))
            self.assertEqual(interval, 60)
            self.assertEqual(directories["output_directory"], os.path.join(directory, "output"))
            self.assertEqual(name_format, config["name_format"])
            self.assertIsNone(resolution)
            config["every_time"] = "0 minutes"
            with open(path, "w", encoding="utf-8") as file:
                json.dump(config, file)
            with self.assertRaises(ValueError):
                main.load_camera_config(path)

    def test_resolution_validation(self):
        config = {
            "camera_1": {"cam_index": 0},
            "until_duration": "17:11:2026 07:00:00", "every_time": "1 minutes",
            "output_directory": "output", "log_directory": "logs",
            "error_directory": "errors", "name_format": "camera_{camera_index}_{timestamp}",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "config.json")
            for value in ([1920, 1080], [31, 24], [0, 24], [True, 24],
                          [32.0, 24], [32], "32x24", None):
                with self.subTest(resolution=value):
                    config["resolution"] = value
                    with open(path, "w", encoding="utf-8") as file:
                        json.dump(config, file)
                    if value == [1920, 1080]:
                        self.assertEqual(main.load_camera_config(path)[-1], (1920, 1080))
                    else:
                        with self.assertRaisesRegex(ValueError, "resolution"):
                            main.load_camera_config(path)

    def test_usb_camera_index_validation(self):
        config = {
            "camera_1": {"cam_index": 0},
            "until_duration": "17:11:2026 07:00:00", "every_time": "1 minutes",
            "output_directory": "output", "log_directory": "logs",
            "error_directory": "errors", "name_format": "camera_{camera_index}_{timestamp}",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "config.json")
            for value in (None, -1, True, 1.0, "0"):
                with self.subTest(cam_index=value):
                    config["camera_1"]["cam_index"] = value
                    with open(path, "w", encoding="utf-8") as file:
                        json.dump(config, file)
                    with self.assertRaisesRegex(ValueError, "cam_index"):
                        main.load_camera_config(path)
            config["camera_1"]["cam_index"] = 0
            config["camera_2"] = {"cam_index": 0}
            with open(path, "w", encoding="utf-8") as file:
                json.dump(config, file)
            with self.assertRaisesRegex(ValueError, "sudah digunakan"):
                main.load_camera_config(path)

    def test_license_config_is_relative_to_application(self):
        validator = main.LicenseValidator("licenses/license.lic")
        self.assertEqual(validator.config_file, os.path.join(main.APP_DIR, "config", "config.ini"))
        self.assertTrue(os.path.isfile(validator.config_file))

    def test_log_and_error_files_are_created(self):
        with tempfile.TemporaryDirectory() as directory:
            directories = {key: os.path.join(directory, key) for key in
                           ("output_directory", "log_directory", "error_directory")}
            logger = main.create_logger(directories)
            try:
                logger.info("Started")
                logger.error("Camera disconnected")
            finally:
                for handler in logger.handlers[:]:
                    handler.close()
                    logger.removeHandler(handler)
            with open(os.path.join(directories["log_directory"], "camera.logs"), encoding="utf-8") as file:
                self.assertIn("Started", file.read())
            with open(os.path.join(directories["error_directory"], "error.logs"), encoding="utf-8") as file:
                self.assertIn("Camera disconnected", file.read())


class RecordingTests(unittest.TestCase):
    def test_other_camera_keeps_recording_when_camera_disconnects(self):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        app = QApplication.instance() or QApplication([])
        recording_started = threading.Event()
        disconnected = threading.Event()
        later_frames = []
        attempts = {0: 0, 1: 0, 2: 0}
        original_save_frame = main.CameraWorker.save_frame

        class FakeCapture:
            def __init__(self, index):
                self.index = index
                attempts[index] += 1
                self.opened = index == 1 or (index == 0 and attempts[index] == 1)
                self.read_count = 0

            def isOpened(self):
                return self.opened

            def get(self, prop):
                return 10

            def read(self):
                if self.index == 0:
                    if self.read_count:
                        disconnected.set()
                        return False, None
                    if not recording_started.wait(2):
                        return False, None
                self.read_count += 1
                time.sleep(0.01)
                return True, np.zeros((24, 32, 3), dtype=np.uint8)

            def release(self):
                pass

        def save_frame(worker, frame, fps, now, clock):
            original_save_frame(worker, frame, fps, now, clock)
            if worker.index == 2 and worker.writer is not None:
                recording_started.set()
                if disconnected.is_set():
                    later_frames.append(1)

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(main.cv2, "VideoCapture", FakeCapture), \
                    patch.object(main.CameraWorker, "save_frame", save_frame), \
                    patch.object(main.CameraWorker, "pause_before_retry", lambda worker: worker.msleep(10)):
                window = main.RecordingVideoApps(
                    [(1, {"cam_index": 0}), (2, {"cam_index": 1}),
                     (3, {"cam_index": 2})],
                    datetime.now() + timedelta(minutes=5), 60,
                    "camera_{camera_index}_{timestamp}", {"output_directory": directory},
                    logging.getLogger("test"),
                )
                window.show()
                deadline = time.monotonic() + 3

                def check():
                    if (len(later_frames) >= 5 and attempts[0] >= 2 and attempts[2] >= 2
                            or time.monotonic() >= deadline):
                        window.close()
                        app.quit()

                timer = QTimer()
                timer.timeout.connect(check)
                timer.start(20)
                app.exec_()
                timer.stop()

            self.assertTrue(disconnected.is_set())
            self.assertGreaterEqual(attempts[0], 2)
            self.assertGreaterEqual(attempts[2], 2)
            self.assertGreaterEqual(len(later_frames), 5)
            self.assertTrue(all(not worker.isRunning() for worker in window.workers))
            files = os.listdir(directory)
            self.assertEqual(len([name for name in files if name.startswith("camera_1_")]), 1)
            connected_files = [name for name in files if name.startswith("camera_2_")]
            self.assertEqual(len(connected_files), 1)
            capture = cv2.VideoCapture(os.path.join(directory, connected_files[0]))
            try:
                self.assertTrue(capture.isOpened())
                self.assertGreaterEqual(int(capture.get(cv2.CAP_PROP_FRAME_COUNT)), 6)
                self.assertTrue(capture.read()[0])
            finally:
                capture.release()

    def test_rotates_real_avi_and_stops_at_deadline(self):
        start = datetime(2026, 11, 17, 6, 58)
        until = start + timedelta(seconds=120)
        frame = np.zeros((24, 32, 3), dtype=np.uint8)
        with tempfile.TemporaryDirectory() as directory:
            worker = main.CameraWorker(
                1, {}, until, 60, "camera_{camera_index}_{timestamp}.avi",
                directory, logging.getLogger("test"),
            )
            worker.save_frame(frame, 10, start, 0)
            worker.save_frame(frame, 10, start + timedelta(seconds=59), 59)
            worker.save_frame(frame, 10, start + timedelta(seconds=60), 60)
            worker.save_frame(frame, 10, until, 120)
            worker.save_frame(frame, 10, until + timedelta(seconds=1), 121)
            self.assertTrue(worker.recording_ended)
            self.assertIsNone(worker.writer)
            files = sorted(os.listdir(directory))
            self.assertEqual(len(files), 2)
            self.assertTrue(all(name.endswith(".avi") and not name.endswith(".avi.avi") for name in files))
            for name, count in zip(files, (2, 1)):
                capture = cv2.VideoCapture(os.path.join(directory, name))
                self.assertTrue(capture.isOpened())
                self.assertEqual(int(capture.get(cv2.CAP_PROP_FRAME_COUNT)), count)
                self.assertTrue(capture.read()[0])
                capture.release()

    def test_window_streams_and_records_after_reconnection(self):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        app = QApplication.instance() or QApplication([])
        camera = {"cam_index": 2}
        captures = []

        class FakeCapture:
            def __init__(self, *args):
                captures.append(self)
                self.args = args
                self.connected = len(captures) > 1

            def isOpened(self):
                return self.connected

            def get(self, prop):
                return 10

            def read(self):
                time.sleep(0.02)
                return True, np.zeros((24, 32, 3), dtype=np.uint8)

            def release(self):
                pass

        with tempfile.TemporaryDirectory() as directory:
            directories = {"output_directory": directory}
            with patch.object(main.cv2, "VideoCapture", FakeCapture), \
                    patch.object(main.CameraWorker, "pause_before_retry", lambda worker: worker.msleep(10)):
                window = main.RecordingVideoApps(
                    [(1, camera)], datetime.now() + timedelta(minutes=5), 60,
                    "camera_{camera_index}_{timestamp}", directories,
                    logging.getLogger("test"), (1920, 1080),
                )
                sizes = []
                window.workers[0].frame_ready.connect(
                    lambda index, image: sizes.append((image.width(), image.height()))
                )
                window.show()
                result = {}

                def finish():
                    result["displayed"] = window.labels[1].pixmap() is not None
                    window.close()
                    app.quit()

                QTimer.singleShot(500, finish)
                app.exec_()
            self.assertTrue(result["displayed"])
            self.assertIn((1920, 1080), sizes)
            self.assertGreaterEqual(len(captures), 2)
            self.assertTrue(all(capture.args == (2,) for capture in captures))
            self.assertFalse(window.workers[0].isRunning())
            files = os.listdir(directory)
            self.assertEqual(len(files), 1)
            capture = cv2.VideoCapture(os.path.join(directory, files[0]))
            self.assertTrue(capture.isOpened())
            ok, frame = capture.read()
            self.assertTrue(ok)
            self.assertEqual((frame.shape[1], frame.shape[0]), (1920, 1080))
            capture.release()


if __name__ == "__main__":
    unittest.main()
