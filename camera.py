"""
Stripped-down Basler camera handler for streaming only.
No recording, no inference — just capture + MJPEG.
Based on the production CameraHandler in tml-vision.
"""

import cv2
import time
import threading
import queue
import os
import numpy as np
from pypylon import pylon


class Cam2Handler:
    def __init__(self, ip: str, config_path: str = ""):
        self.ip = ip
        self.config_path = config_path
        self.camera = None
        self._find_camera()

        self._frame_queue = queue.Queue(maxsize=128)
        self._lock = threading.Lock()

        self._is_running = False
        self._connected = False

        self._capture_thread = None
        self._write_thread = None
        self._latest_frame = None
        self._cached_jpeg = None
        self._fps = 0

    def _find_camera(self):
        try:
            tl = pylon.TlFactory.GetInstance()
            for dev in tl.EnumerateDevices():
                if dev.GetIpAddress() == self.ip:
                    self.camera = pylon.InstantCamera(tl.CreateDevice(dev))
                    self._connected = True
                    print(f"✅ Cam2 found at {self.ip}")
                    return
            self.camera = None
            self._connected = False
            print(f"⚠️ Cam2 ({self.ip}) not found on network.")
        except Exception as e:
            self.camera = None
            self._connected = False
            print(f"⚠️ Error finding cam2: {e}")

    def start(self):
        if not self.camera:
            print("⚠️ Cam2 not connected, will retry in capture loop.")
        if self._is_running:
            return

        if self.camera:
            self._open_camera()

        self._is_running = True
        self._capture_thread = threading.Thread(target=self._capture, daemon=True)
        self._write_thread = threading.Thread(target=self._write, daemon=True)
        self._capture_thread.start()
        self._write_thread.start()
        print("🟢 Cam2 streaming started.")

    def _open_camera(self):
        try:
            self.camera.Open()
            if self.config_path and os.path.exists(self.config_path):
                pylon.FeaturePersistence.Load(
                    self.config_path, self.camera.GetNodeMap(), True
                )
            self.camera.AcquisitionMode.SetValue("Continuous")
            self.camera.StartGrabbing(pylon.GrabStrategy_LatestImageOnly)
            self._connected = True
        except Exception as e:
            print(f"⚠️ Error opening cam2: {e}")
            self.camera = None
            self._connected = False

    def stop(self):
        if not self._is_running:
            return
        self._is_running = False
        if self._capture_thread:
            self._capture_thread.join(timeout=2)
        if self._write_thread:
            self._write_thread.join(timeout=2)
        if self.camera and self.camera.IsGrabbing():
            self.camera.StopGrabbing()
        if self.camera and self.camera.IsOpen():
            self.camera.Close()
        print("🔴 Cam2 streaming stopped.")

    def _no_signal_frame(self):
        f = np.full((600, 800, 3), 40, dtype=np.uint8)
        cv2.putText(
            f, "Cam2 - No Signal", (50, 300),
            cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 255), 3,
        )
        return f

    def _capture(self):
        backoff = 1.0
        while self._is_running:
            # Auto-reconnect if camera lost
            if not self.camera:
                self._find_camera()
                if not self.camera:
                    with self._lock:
                        self._latest_frame = self._no_signal_frame()
                    time.sleep(backoff)
                    backoff = min(backoff * 2, 8)
                    continue
                self._open_camera()
                if not self._connected:
                    continue
                backoff = 1.0

            try:
                grab = self.camera.RetrieveResult(
                    5000, pylon.TimeoutHandling_ThrowException
                )
                try:
                    if grab.GrabSucceeded():
                        try:
                            self._frame_queue.put_nowait(grab.GetArray())
                        except queue.Full:
                            pass
                        self._connected = True
                    backoff = 1.0
                finally:
                    grab.Release()
            except Exception:
                if self._connected:
                    print("⚠️ Cam2 disconnected.")
                self._connected = False
                self.camera = None
                with self._lock:
                    self._latest_frame = self._no_signal_frame()
                time.sleep(backoff)
                backoff = min(backoff * 2, 8)

    def _write(self):
        frame_count = 0
        start_time = time.time()
        while self._is_running or not self._frame_queue.empty():
            try:
                frame = self._frame_queue.get(timeout=1.0)
                with self._lock:
                    old_frame = self._latest_frame
                    self._latest_frame = frame.copy()
                    del old_frame

                    # Pre-encode JPEG for the MJPEG stream
                    r = self._latest_frame
                    if len(r.shape) == 2:
                        r = cv2.cvtColor(r, cv2.COLOR_BayerRG2RGB)
                    r = cv2.resize(r, (800, 600))
                    cv2.putText(
                        r, f"FPS: {self._fps:.2f}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2,
                    )
                    ok, buf = cv2.imencode(
                        ".jpg", r, [cv2.IMWRITE_JPEG_QUALITY, 70]
                    )
                    if ok:
                        self._cached_jpeg = buf.tobytes()

                frame_count += 1
                elapsed = time.time() - start_time
                if elapsed >= 1.0:
                    self._fps = frame_count / elapsed
                    frame_count = 0
                    start_time = time.time()
                self._frame_queue.task_done()
            except queue.Empty:
                continue

    def get_mjpeg_frame(self):
        with self._lock:
            if self._cached_jpeg is not None:
                return self._cached_jpeg
            f = self._no_signal_frame()
        ok, buf = cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 70])
        return buf.tobytes() if ok else None
