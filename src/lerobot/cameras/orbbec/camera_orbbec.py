# ============================================================================
# V4L2-based OrbbecCamera implementation
#
# DaBai DC1 exposes TWO USB devices per camera:
#   PID 0x0557 = RGB color camera (standard UVC, works via V4L2 /dev/video*)
#   PID 0x0657 = Depth sensor    (vendor-specific OpenNI, used by pyorbbecsdk)
#
# pyorbbecsdk opens 0x0657 and its get_data() returns all-0xFF garbage for
# color frames.  The actual color data lives on 0x0557.
#
# This implementation uses OpenCV VideoCapture (V4L2) for color, and only
# falls back to pyorbbecsdk for device discovery (serial numbers).
# ============================================================================

import glob
import logging
import os
import time
from threading import Event, Lock, Thread
from typing import Any, Dict, List

import cv2
import numpy as np

ob = None
try:
    import pyorbbecsdk as ob
except Exception as e:
    logging.info(f"Could not import pyorbbecsdk: {e}")

from lerobot.errors import DeviceAlreadyConnectedError, DeviceNotConnectedError

from ..camera import Camera
from ..configs import ColorMode
from ..utils import get_cv2_rotation
from .configuration_orbbec import OrbbecCameraConfig

logger = logging.getLogger(__name__)


def _v4l2_node_is_capture_device(idx_str: str) -> bool:
    """Skip UVC metadata / secondary nodes that are not MJPEG/YUYV capture endpoints."""
    name_path = f"/sys/class/video4linux/video{idx_str}/name"
    try:
        name = open(name_path, encoding="utf-8", errors="replace").read().strip().lower()
    except OSError:
        return True
    if "metadata" in name or "meta data" in name:
        return False
    return True


def _usb_parent_port_id(usb_iface_path: str) -> str:
    """
    Given sysfs path to a USB interface (e.g. .../1-8.3.2:1.0), return a stable
    parent port id (e.g. '1-8.3') so color (0557) and depth (0657) siblings match.
    """
    # usb_iface_path ends with 'X.Y.Z:1.N' or 'X.Y.Z' — parent USB device dir is dirname(iface)
    devdir = os.path.dirname(usb_iface_path) if ":" in os.path.basename(usb_iface_path) else usb_iface_path
    # dirname of .../1-8.3.2 is .../1-8.3 — but actually iface is .../1-8.3.2/1-8.3.2:1.0, parent is .../1-8.3.2
    base = os.path.basename(devdir)  # e.g. 1-8.3.2
    if "." in base:
        return base.rsplit(".", 1)[0]  # 1-8.3
    return base


def _find_v4l2_devices_for_orbbec() -> Dict[str, str]:
    """
    Map Orbbec serial numbers -> /dev/video* paths.

    Uses pyorbbecsdk to discover serial numbers (via 0x0657 depth devices),
    then matches them to V4L2 color devices (PID 0x0557) by **USB parent port**
    (same hub port as the depth sensor, e.g. 1-8.3.2 color vs 1-8.3.4 depth).
    """
    sn_to_video: Dict[str, str] = {}

    if ob is None:
        return sn_to_video

    # Step 1: serial numbers from SDK (order is not guaranteed — we remap below)
    try:
        context = ob.Context()
        device_list = context.query_devices()
        sdk_sns: List[str] = []
        for i in range(device_list.get_count()):
            device = device_list.get_device_by_index(i)
            info = device.get_device_info()
            sn = info.get_serial_number() if hasattr(info, "get_serial_number") else "unknown"
            sdk_sns.append(sn)
    except Exception as e:
        logger.warning(f"Could not query Orbbec devices via SDK: {e}")
        return sn_to_video

    # Step 1b: map depth (0657) serial -> USB parent port id via sysfs
    sn_to_depth_parent: Dict[str, str] = {}
    for usb_dev in glob.glob("/sys/bus/usb/devices/*"):
        if not os.path.isfile(os.path.join(usb_dev, "idVendor")):
            continue
        try:
            vid = open(os.path.join(usb_dev, "idVendor")).read().strip()
            pid = open(os.path.join(usb_dev, "idProduct")).read().strip()
        except OSError:
            continue
        if vid != "2bc5" or pid != "0657":
            continue
        try:
            serial = open(os.path.join(usb_dev, "serial")).read().strip()
        except OSError:
            continue
        parent_port = _usb_parent_port_id(usb_dev)
        sn_to_depth_parent[serial] = parent_port

    # Step 2: find capture /dev/video* for Orbbec color (VID 2bc5, PID 0557)
    video_devs: List[Dict[str, str]] = []
    for dev_path in sorted(glob.glob("/dev/video*")):
        idx_str = dev_path.replace("/dev/video", "")
        if not idx_str.isdigit():
            continue
        if not _v4l2_node_is_capture_device(idx_str):
            continue
        sys_link = f"/sys/class/video4linux/video{idx_str}/device"
        if not os.path.exists(sys_link):
            continue
        real = os.path.realpath(sys_link)
        usb_dev_dir = os.path.realpath(os.path.join(real, ".."))
        try:
            vid = open(os.path.join(usb_dev_dir, "idVendor")).read().strip()
            pid = open(os.path.join(usb_dev_dir, "idProduct")).read().strip()
        except OSError:
            continue
        if vid != "2bc5" or pid != "0557":
            continue
        # Open without forcing CAP_V4L2 — avoids spurious warnings on some nodes
        cap = cv2.VideoCapture(dev_path)
        if not cap.isOpened():
            continue
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()
        if w <= 0 or h <= 0:
            continue
        parent_port = _usb_parent_port_id(usb_dev_dir)
        video_devs.append({"path": dev_path, "parent_port": parent_port})

    if not video_devs:
        logger.warning(
            "No /dev/video* capture nodes found for Orbbec color (PID 0x0557). "
            "Rebind USB: sudo sh -c 'echo <path> > /sys/bus/usb/drivers/usb/unbind' && "
            "sudo sh -c 'echo <path> > /sys/bus/usb/drivers/usb/bind'"
        )
        return sn_to_video

    # Step 3: match each SN to color device on same USB parent port as depth 0657
    port_to_video = {d["parent_port"]: d["path"] for d in video_devs}
    for sn in sdk_sns:
        port = sn_to_depth_parent.get(sn)
        if port and port in port_to_video:
            sn_to_video[sn] = port_to_video[port]
            logger.info(f"Mapped Orbbec SN={sn} -> {port_to_video[port]} (USB hub {port})")

    # Fallback: positional pairing if sysfs serial missing
    if len(sn_to_video) < len(sdk_sns):
        video_sorted = sorted(video_devs, key=lambda d: d["parent_port"])
        for i, sn in enumerate(sdk_sns):
            if sn in sn_to_video:
                continue
            if i < len(video_sorted):
                sn_to_video[sn] = video_sorted[i]["path"]
                logger.warning(
                    f"Mapped Orbbec SN={sn} -> {video_sorted[i]['path']} (fallback index {i}; "
                    "check USB serial under /sys/bus/usb/devices for 0657)"
                )

    return sn_to_video


_orbbec_sn_to_video: Dict[str, str] | None = None


def _get_sn_to_video_map() -> Dict[str, str]:
    global _orbbec_sn_to_video
    if _orbbec_sn_to_video is None:
        _orbbec_sn_to_video = _find_v4l2_devices_for_orbbec()
    return _orbbec_sn_to_video


class OrbbecCamera(Camera):
    """
    Orbbec camera using V4L2 (OpenCV VideoCapture) for color capture.

    DaBai DC1's color data lives on a separate UVC device (PID 0x0557) from
    the depth sensor (PID 0x0657).  pyorbbecsdk connects to the depth device
    and returns corrupted color data.  This class bypasses pyorbbecsdk for
    color and uses the standard V4L2 path instead.
    """

    def __init__(self, config: OrbbecCameraConfig):
        super().__init__(config)
        self.config = config

        self.serial_number = getattr(config, "serial_number_or_name", None)
        self.fps = getattr(config, "fps", 30)
        self.color_mode = getattr(config, "color_mode", ColorMode.RGB)
        self.use_depth = getattr(config, "use_depth", False)
        self.warmup_s = getattr(config, "warmup_s", 1.0)

        self._cap: cv2.VideoCapture | None = None
        self._video_path: str | None = None

        self.thread: Thread | None = None
        self.stop_event: Event | None = None
        self.frame_lock: Lock = Lock()
        self.latest_frame: np.ndarray | None = None
        self.new_frame_event: Event = Event()

        rotation_val = getattr(config, "rotation", 0)
        self.rotation: int | None = get_cv2_rotation(rotation_val)

        self.capture_width = getattr(self, "width", 640)
        self.capture_height = getattr(self, "height", 480)

    def __str__(self) -> str:
        return f"{self.__class__.__name__}({self.serial_number})"

    @property
    def device(self):
        return self._cap

    @device.setter
    def device(self, val):
        self._cap = val

    @property
    def pipeline(self):
        return self._cap

    @pipeline.setter
    def pipeline(self, val):
        self._cap = val

    @property
    def is_connected(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    def connect(self, warmup: bool = True):
        if self.is_connected:
            raise DeviceAlreadyConnectedError(f"{self} is already connected.")

        sn_map = _get_sn_to_video_map()
        video_path = sn_map.get(self.serial_number)

        if video_path is None:
            global _orbbec_sn_to_video
            _orbbec_sn_to_video = None
            sn_map = _get_sn_to_video_map()
            video_path = sn_map.get(self.serial_number)

        if video_path is None:
            raise ConnectionError(
                f"No V4L2 video device found for Orbbec camera {self.serial_number}. "
                "Ensure the UVC interfaces are bound. Try:\n"
                "  sudo sh -c 'echo <usb-path> > /sys/bus/usb/drivers/usb/unbind'\n"
                "  sudo sh -c 'echo <usb-path> > /sys/bus/usb/drivers/usb/bind'"
            )

        self._video_path = video_path
        # Default backend on Linux is V4L2; avoid CAP_V4L2 here (reduces noisy warnings on some nodes).
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise ConnectionError(f"Could not open {video_path} for {self}")

        fps_target = int(self.fps or 30)
        w_target = int(getattr(self, "width", 640) or 640)
        h_target = int(getattr(self, "height", 480) or 480)

        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, w_target)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h_target)
        cap.set(cv2.CAP_PROP_FPS, fps_target)

        self._cap = cap

        actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        actual_fps = cap.get(cv2.CAP_PROP_FPS)

        if self.rotation in [cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE]:
            self.width, self.height = actual_h, actual_w
        else:
            self.width, self.height = actual_w, actual_h
        self.capture_width, self.capture_height = actual_w, actual_h
        self.fps = actual_fps

        logger.info(
            f"{self} connected via V4L2: {video_path} "
            f"{actual_w}x{actual_h}@{actual_fps:.0f}fps"
        )

        if warmup:
            n_warmup = max(5, int(actual_fps * self.warmup_s))
            for _ in range(n_warmup):
                cap.read()

    @staticmethod
    def find_cameras() -> List[Dict[str, Any]]:
        found_cameras_info = []
        if ob is None:
            return found_cameras_info

        try:
            context = ob.Context()
            device_list = context.query_devices()

            for i in range(device_list.get_count()):
                device = device_list.get_device_by_index(i)
                device_info = device.get_device_info()
                sn = (
                    device_info.get_serial_number()
                    if hasattr(device_info, "get_serial_number")
                    else "unknown"
                )

                camera_info = {
                    "name": "Orbbec Camera",
                    "type": "Orbbec",
                    "id": sn,
                    "firmware_version": "N/A",
                    "hardware_version": "N/A",
                    "default_stream_profile": {
                        "stream_type": "color",
                        "format": "MJPG",
                        "width": 640,
                        "height": 480,
                        "fps": 30,
                    },
                }
                found_cameras_info.append(camera_info)

        except Exception as e:
            logger.warning(f"Error finding Orbbec cameras: {e}")

        return found_cameras_info

    def read(self, color_mode: ColorMode | None = None, timeout_ms: int = 500) -> np.ndarray:
        if not self.is_connected:
            raise DeviceNotConnectedError(f"{self} is not connected.")

        requested_color_mode = self.color_mode if color_mode is None else color_mode
        start = time.perf_counter()

        ret, frame = self._cap.read()
        if not ret or frame is None:
            raise RuntimeError(f"{self} read failed: VideoCapture.read() returned {ret}")

        out = self._postprocess_image(frame, requested_color_mode)
        logger.debug(f"{self} read took: {(time.perf_counter() - start)*1e3:.1f}ms")
        return out

    def read_depth(self, timeout_ms: int = 500) -> np.ndarray:
        raise RuntimeError(
            f"Depth capture is not supported via V4L2 for {self}. "
            "DaBai DC1 depth requires pyorbbecsdk which has known issues."
        )

    def _postprocess_image(
        self, image: np.ndarray, color_mode: ColorMode | None = None, depth_frame: bool = False
    ) -> np.ndarray:
        processed_image = image

        if not depth_frame:
            requested = self.color_mode if color_mode is None else color_mode
            if requested == ColorMode.RGB:
                processed_image = cv2.cvtColor(processed_image, cv2.COLOR_BGR2RGB)
            elif requested != ColorMode.BGR:
                raise ValueError(f"Unsupported color mode for {self}: {requested}")

        if self.rotation in [cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE]:
            processed_image = cv2.rotate(processed_image, self.rotation)

        return np.ascontiguousarray(processed_image)

    def _read_loop(self):
        while not self.stop_event.is_set():
            try:
                color_image = self.read(timeout_ms=500)
                with self.frame_lock:
                    self.latest_frame = color_image
                self.new_frame_event.set()
            except DeviceNotConnectedError:
                break
            except Exception as e:
                logger.warning(f"Error reading frame in background thread for {self}: {e}")

    def _start_read_thread(self) -> None:
        if self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=0.1)
        if self.stop_event is not None:
            self.stop_event.set()

        self.stop_event = Event()
        self.thread = Thread(target=self._read_loop, args=(), name=f"{self}_read_loop")
        self.thread.daemon = True
        self.thread.start()

    def _stop_read_thread(self):
        if self.stop_event is not None:
            self.stop_event.set()

        if self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=2.0)

        self.thread = None
        self.stop_event = None

    def async_read(self, timeout_ms: float = 1000) -> np.ndarray:
        if not self.is_connected:
            raise DeviceNotConnectedError(f"{self} is not connected.")

        if self.thread is None or not self.thread.is_alive():
            self._start_read_thread()

        if not self.new_frame_event.wait(timeout=timeout_ms / 1000.0):
            thread_alive = self.thread is not None and self.thread.is_alive()
            raise TimeoutError(
                f"Timed out waiting for frame from camera {self} after {timeout_ms} ms. "
                f"Read thread alive: {thread_alive}."
            )

        with self.frame_lock:
            frame = self.latest_frame
            self.new_frame_event.clear()

        if frame is None:
            raise RuntimeError(f"Internal error: Event set but no frame available for {self}.")

        return frame

    def disconnect(self):
        if not self.is_connected and self.thread is None:
            raise DeviceNotConnectedError(
                f"Attempted to disconnect {self}, but it appears already disconnected."
            )

        if self.thread is not None:
            self._stop_read_thread()

        if self._cap is not None:
            self._cap.release()
            self._cap = None

        logger.info(f"{self} disconnected.")
