# import logging
# import time
# from threading import Event, Lock, Thread
# from typing import Any, Dict, List

# import cv2
# import numpy as np

# ob = None
# try:
#     import pyorbbecsdk as ob
# except Exception as e:
#     logging.info(f"Could not import pyorbbecsdk: {e}")

# from lerobot.errors import DeviceAlreadyConnectedError, DeviceNotConnectedError

# from ..camera import Camera
# from ..configs import ColorMode
# from ..utils import get_cv2_rotation
# from .configuration_orbbec import OrbbecCameraConfig

# logger = logging.getLogger(__name__)


# class OrbbecCamera(Camera):
#     """
#     Manages interactions with Orbbec cameras for frame and depth recording.
#     """

#     def __init__(self, config: OrbbecCameraConfig):
#         super().__init__(config)
#         self.config = config
#         self.serial_number = config.serial_number_or_name
#         self.fps = config.fps
#         self.color_mode = config.color_mode
#         self.use_depth = config.use_depth
#         self.warmup_s = config.warmup_s

#         self.context = None
#         self.device = None
#         self.pipeline = None
#         self.config = None

#         self.thread: Thread | None = None
#         self.stop_event: Event | None = None
#         self.frame_lock: Lock = Lock()
#         self.latest_frame: np.ndarray | None = None
#         self.new_frame_event: Event = Event()

#         self.rotation: int | None = get_cv2_rotation(config.rotation)

#         if self.height and self.width:
#             self.capture_width, self.capture_height = self.width, self.height
#             if self.rotation in [cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE]:
#                 self.capture_width, self.capture_height = self.height, self.width

#     def __str__(self) -> str:
#         return f"{self.__class__.__name__}({self.serial_number})"

#     @property
#     def is_connected(self) -> bool:
#         return self.device is not None and self.pipeline is not None

#     def connect(self, warmup: bool = True):
#         if self.is_connected:
#             raise DeviceAlreadyConnectedError(f"{self} is already connected.")

#         if ob is None:
#             raise ImportError("pyorbbecsdk is not installed or could not be imported.")

#         try:
#             # 初始化上下文
#             self.context = ob.Context()
            
#             # 查找设备
#             device_list = self.context.query_devices()
#             if device_list.get_count() == 0:
#                 raise ConnectionError("No Orbbec devices found.")
            
#             # 查找指定序列号的设备
#             target_device = None
#             for i in range(device_list.get_count()):
#                 device = device_list.get_device_by_index(i)
#                 # 获取设备信息
#                 device_info = device.get_device_info()
#                 # 尝试从设备信息中获取序列号
#                 serial_number = device_info.get_serial_number() if hasattr(device_info, 'get_serial_number') else "unknown"
#                 if serial_number == self.serial_number:
#                     target_device = device
#                     break
            
#             if not target_device:
#                 # 如果没有找到指定序列号的设备，使用第一个设备
#                 target_device = device_list.get_device_by_index(0)
#                 # 获取设备信息
#                 device_info = target_device.get_device_info()
#                 # 尝试从设备信息中获取序列号
#                 self.serial_number = device_info.get_serial_number() if hasattr(device_info, 'get_serial_number') else "unknown"
#                 logger.warning(f"Device with serial {self.config.serial_number_or_name} not found, using {self.serial_number}")
            
#             self.device = target_device
#             self.pipeline = ob.Pipeline(self.context)
#             # 修改：不传递 context 参数，使用空构造函数
#             self.pipeline = ob.Pipeline()
            
#             # 配置流
#             config = ob.Config()
#             if self.width and self.height and self.fps:
#                 config.enable_stream(ob.StreamType.COLOR, self.capture_width, self.capture_height, ob.PixelFormat.RGB888, self.fps)
#                 if self.use_depth:
#                     config.enable_stream(ob.StreamType.DEPTH, self.capture_width, self.capture_height, ob.PixelFormat.DEPTH16, self.fps)
#             else:
#                 config.enable_stream(ob.StreamType.COLOR)
#                 if self.use_depth:
#                     config.enable_stream(ob.StreamType.DEPTH)
            
#             # 启动流
#             self.pipeline.start(config)
            
#             # 获取流信息
#             self._configure_capture_settings()
            
#             if warmup:
#                 time.sleep(1)
#                 start_time = time.time()
#                 while time.time() - start_time < self.warmup_s:
#                     self.read()
#                     time.sleep(0.1)
            
#             logger.info(f"{self} connected.")
            
#         except Exception as e:
#             self.context = None
#             self.device = None
#             self.pipeline = None
#             raise ConnectionError(f"Failed to open {self}: {e}") from e

#     @staticmethod
#     def find_cameras() -> List[Dict[str, Any]]:
#         found_cameras_info = []
#         if ob is None:
#             logger.warning("pyorbbecsdk is not installed or could not be imported.")
#             return found_cameras_info
        
#         try:
#             context = ob.Context()
#             device_list = context.query_devices()
            
#             for i in range(device_list.get_count()):
#                 device = device_list.get_device_by_index(i)
#                 # 获取设备信息
#                 device_info = device.get_device_info()
#                 camera_info = {
#                     "name": "Orbbec Camera",
#                     "type": "Orbbec",
#                     # 尝试从设备信息中获取序列号
#                     "id": device_info.get_serial_number() if hasattr(device_info, 'get_serial_number') else "unknown",
#                     "firmware_version": "N/A",
#                     "hardware_version": "N/A",
#                 }
                
#                 # 获取默认流配置
#                 try:
#                     pipeline = ob.Pipeline()  # 不传递 context 参数
#                     config = ob.Config()
#                     config.enable_stream(ob.StreamType.COLOR)
#                     profile = pipeline.start(config)
#                     color_profile = profile.get_stream(ob.StreamType.COLOR).as_video_stream_profile()
#                     camera_info["default_stream_profile"] = {
#                         "stream_type": "color",
#                         "format": "RGB888",
#                         "width": color_profile.get_width(),
#                         "height": color_profile.get_height(),
#                         "fps": color_profile.get_fps(),
#                     }
#                     pipeline.stop()
#                 except Exception as e:
#                     logger.warning(f"Error getting stream profile: {e}")
                
#                 found_cameras_info.append(camera_info)
                
#         except Exception as e:
#             logger.warning(f"Error finding Orbbec cameras: {e}")
        
#         return found_cameras_info

#     def _configure_capture_settings(self) -> None:
#         if not self.is_connected:
#             raise DeviceNotConnectedError(f"Cannot validate settings for {self} as it is not connected.")
        
#         profile = self.pipeline.get_active_profile()
#         color_profile = profile.get_stream(ob.StreamType.COLOR).as_video_stream_profile()
        
#         if self.fps is None:
#             self.fps = color_profile.get_fps()
        
#         if self.width is None or self.height is None:
#             actual_width = color_profile.get_width()
#             actual_height = color_profile.get_height()
#             if self.rotation in [cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE]:
#                 self.width, self.height = actual_height, actual_width
#                 self.capture_width, self.capture_height = actual_width, actual_height
#             else:
#                 self.width, self.height = actual_width, actual_height
#                 self.capture_width, self.capture_height = actual_width, actual_height

#     def read(self, color_mode: ColorMode | None = None, timeout_ms: int = 200) -> np.ndarray:
#         if not self.is_connected:
#             raise DeviceNotConnectedError(f"{self} is not connected.")
        
#         start_time = time.perf_counter()
        
#         try:
#             frames = self.pipeline.wait_for_frames(timeout_ms)
#             color_frame = frames.get_color_frame()
            
#             if not color_frame:
#                 raise RuntimeError(f"{self} read failed: No color frame.")
            
#             color_image_raw = np.asanyarray(color_frame.get_data())
#             color_image_processed = self._postprocess_image(color_image_raw, color_mode)
            
#             read_duration_ms = (time.perf_counter() - start_time) * 1e3
#             logger.debug(f"{self} read took: {read_duration_ms:.1f}ms")
            
#             return color_image_processed
            
#         except Exception as e:
#             raise RuntimeError(f"{self} read failed: {e}") from e

#     def read_depth(self, timeout_ms: int = 200) -> np.ndarray:
#         if not self.is_connected:
#             raise DeviceNotConnectedError(f"{self} is not connected.")
#         if not self.use_depth:
#             raise RuntimeError(f"Failed to capture depth frame '.read_depth()'. Depth stream is not enabled for {self}.")
        
#         start_time = time.perf_counter()
        
#         try:
#             frames = self.pipeline.wait_for_frames(timeout_ms)
#             depth_frame = frames.get_depth_frame()
            
#             if not depth_frame:
#                 raise RuntimeError(f"{self} read_depth failed: No depth frame.")
            
#             depth_map = np.asanyarray(depth_frame.get_data())
#             depth_map_processed = self._postprocess_image(depth_map, depth_frame=True)
            
#             read_duration_ms = (time.perf_counter() - start_time) * 1e3
#             logger.debug(f"{self} read_depth took: {read_duration_ms:.1f}ms")
            
#             return depth_map_processed
            
#         except Exception as e:
#             raise RuntimeError(f"{self} read_depth failed: {e}") from e

#     def _postprocess_image(
#         self, image: np.ndarray, color_mode: ColorMode | None = None, depth_frame: bool = False
#     ) -> np.ndarray:
#         if color_mode and color_mode not in (ColorMode.RGB, ColorMode.BGR):
#             raise ValueError(
#                 f"Invalid requested color mode '{color_mode}'. Expected {ColorMode.RGB} or {ColorMode.BGR}."
#             )
        
#         if depth_frame:
#             h, w = image.shape
#         else:
#             h, w, c = image.shape
#             if c != 3:
#                 raise RuntimeError(f"{self} frame channels={c} do not match expected 3 channels (RGB/BGR).")
        
#         if h != self.capture_height or w != self.capture_width:
#             raise RuntimeError(
#                 f"{self} frame width={w} or height={h} do not match configured width={self.capture_width} or height={self.capture_height}."
#             )
        
#         processed_image = image
#         if not depth_frame and self.color_mode == ColorMode.BGR:
#             processed_image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
        
#         if self.rotation in [cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE]:
#             processed_image = cv2.rotate(processed_image, self.rotation)
        
#         return processed_image

#     def _read_loop(self):
#         while not self.stop_event.is_set():
#             try:
#                 color_image = self.read(timeout_ms=500)
                
#                 with self.frame_lock:
#                     self.latest_frame = color_image
#                 self.new_frame_event.set()
                
#             except DeviceNotConnectedError:
#                 break
#             except Exception as e:
#                 logger.warning(f"Error reading frame in background thread for {self}: {e}")

#     def _start_read_thread(self) -> None:
#         if self.thread is not None and self.thread.is_alive():
#             self.thread.join(timeout=0.1)
#         if self.stop_event is not None:
#             self.stop_event.set()
        
#         self.stop_event = Event()
#         self.thread = Thread(target=self._read_loop, args=(), name=f"{self}_read_loop")
#         self.thread.daemon = True
#         self.thread.start()

#     def _stop_read_thread(self):
#         if self.stop_event is not None:
#             self.stop_event.set()
        
#         if self.thread is not None and self.thread.is_alive():
#             self.thread.join(timeout=2.0)
        
#         self.thread = None
#         self.stop_event = None

#     def async_read(self, timeout_ms: float = 200) -> np.ndarray:
#         if not self.is_connected:
#             raise DeviceNotConnectedError(f"{self} is not connected.")
        
#         if self.thread is None or not self.thread.is_alive():
#             self._start_read_thread()
        
#         if not self.new_frame_event.wait(timeout=timeout_ms / 1000.0):
#             thread_alive = self.thread is not None and self.thread.is_alive()
#             raise TimeoutError(
#                 f"Timed out waiting for frame from camera {self} after {timeout_ms} ms. "
#                 f"Read thread alive: {thread_alive}."
#             )
        
#         with self.frame_lock:
#             frame = self.latest_frame
#             self.new_frame_event.clear()
        
#         if frame is None:
#             raise RuntimeError(f"Internal error: Event set but no frame available for {self}.")
        
#         return frame

#     def disconnect(self):
#         if not self.is_connected and self.thread is None:
#             raise DeviceNotConnectedError(
#                 f"Attempted to disconnect {self}, but it appears already disconnected."
#             )
        
#         if self.thread is not None:
#             self._stop_read_thread()
        
#         if self.pipeline is not None:
#             self.pipeline.stop()
#             self.pipeline = None
        
#         if self.device is not None:
#             self.device = None
        
#         if self.context is not None:
#             self.context = None
        
#         logger.info(f"{self} disconnected.")
import logging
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
# from lerobot.cameras.configs import OrbbecCameraConfig

logger = logging.getLogger(__name__)


class OrbbecCamera(Camera):
    """
    Manages interactions with Orbbec cameras for frame and depth recording.
    (Customized for Orbbec SDK v1.x - DaBai DC1 Compatibility)
    """

    def __init__(self, config: OrbbecCameraConfig):
        super().__init__(config)
        self.config = config
        
        # 使用 getattr 防御性获取属性，防止老版本配置类缺少字段报错
        self.serial_number = getattr(config, 'serial_number_or_name', None)
        self.fps = getattr(config, 'fps', 30)
        self.color_mode = getattr(config, 'color_mode', ColorMode.RGB if hasattr(ColorMode, 'RGB') else 'rgb')
        self.use_depth = getattr(config, 'use_depth', False)
        self.warmup_s = getattr(config, 'warmup_s', 0)

        self.context = None
        self.device = None
        self.pipeline = None

        self.thread: Thread | None = None
        self.stop_event: Event | None = None
        self.frame_lock: Lock = Lock()
        self.latest_frame: np.ndarray | None = None
        self.new_frame_event: Event = Event()

        # 安全获取 rotation
        rotation_val = getattr(config, 'rotation', 0)
        self.rotation: int | None = get_cv2_rotation(rotation_val)

        # 尺寸将通过抓帧动态获取，这里设置默认值
        self.capture_width = getattr(self, 'width', 640)
        self.capture_height = getattr(self, 'height', 480)

    def __str__(self) -> str:
        return f"{self.__class__.__name__}({self.serial_number})"

    @property
    def is_connected(self) -> bool:
        return self.device is not None and self.pipeline is not None

    def connect(self, warmup: bool = True):
        if self.is_connected:
            raise DeviceAlreadyConnectedError(f"{self} is already connected.")

        if ob is None:
            raise ImportError("pyorbbecsdk is not installed or could not be imported.")

        try:
            self.context = ob.Context()
            device_list = self.context.query_devices()
            if device_list.get_count() == 0:
                raise ConnectionError("No Orbbec devices found.")
            
            target_device = None
            for i in range(device_list.get_count()):
                device = device_list.get_device_by_index(i)
                device_info = device.get_device_info()
                sn = device_info.get_serial_number() if hasattr(device_info, 'get_serial_number') else "unknown"
                if sn == self.serial_number:
                    target_device = device
                    break
            
            if not target_device:
                target_device = device_list.get_device_by_index(0)
                device_info = target_device.get_device_info()
                self.serial_number = device_info.get_serial_number() if hasattr(device_info, 'get_serial_number') else "unknown"
                logger.warning(f"Device not found, using {self.serial_number}")
            
            self.device = target_device
            
            # [关键修复 1] 必须把 device 传给 Pipeline，否则它永远只打开第一台相机
            try:
                self.pipeline = ob.Pipeline(self.device)
            except Exception as e:
                logger.warning(f"Pipeline(device) failed, falling back to Pipeline(). Multi-camera may fail: {e}")
                self.pipeline = ob.Pipeline()
            
            # --- 限流修改开始 ---
            config_obj = ob.Config()
            try:
                # 尝试获取彩色流配置
                profile_list = self.pipeline.get_stream_profile_list(ob.OBSensorType.COLOR_SENSOR)
                # 尝试多种分辨率组合
                fps_target = int(getattr(self, "fps", 30) or 30)
                for res in [(640, 480), (1280, 720)]:
                    # 优先尝试未压缩 RGB（更不容易出现 MJPG 解码失败）；失败再回退 MJPG
                    try:
                        color_profile = profile_list.get_video_stream_profile(
                            res[0], res[1], ob.OBFormat.RGB, fps_target
                        )
                        config_obj.enable_stream(color_profile)
                        logger.info(
                            f"[{self.serial_number}] 成功开启 {res[0]}x{res[1]} RGB@{fps_target} 彩色流"
                        )
                        break
                    except Exception:
                        try:
                            color_profile = profile_list.get_video_stream_profile(
                                res[0], res[1], ob.OBFormat.MJPG, fps_target
                            )
                            config_obj.enable_stream(color_profile)
                            logger.info(
                                f"[{self.serial_number}] 成功开启 {res[0]}x{res[1]} MJPG@{fps_target} 彩色流"
                            )
                            break
                        except Exception:
                            continue
            except Exception as e:
                logger.warning(f"[{self.serial_number}] 配置流失败，使用默认配置: {e}")
                # 保底方案：使用默认配置
                try:
                    profile_list = self.pipeline.get_stream_profile_list(ob.OBSensorType.COLOR_SENSOR)
                    config_obj.enable_stream(profile_list.get_default_video_stream_profile())
                except Exception:
                    pass
            
            self.pipeline.start(config_obj)
            # --- 限流修改结束 ---
            
            self._configure_capture_settings()
            
            if warmup:
                time.sleep(1)
                start_time = time.time()
                while time.time() - start_time < self.warmup_s:
                    try:
                        # [关键修复 2] 捕获预热阶段的超时异常，防止因为相机启动慢而直接崩溃
                        self.read(timeout_ms=2000)
                    except Exception:
                        pass
                    time.sleep(0.1)
            
            logger.info(f"{self} connected.")
            
        except Exception as e:
            self.context = None
            self.device = None
            self.pipeline = None
            raise ConnectionError(f"Failed to open {self}: {e}") from e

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
                sn = device_info.get_serial_number() if hasattr(device_info, 'get_serial_number') else "unknown"
                
                camera_info = {
                    "name": "Orbbec Camera",
                    "type": "Orbbec",
                    "id": sn,
                    "firmware_version": "N/A",
                    "hardware_version": "N/A",
                }
                
                try:
                    # [关键修复 1] 探测分辨率时也要传 device，否则依然会冲突
                    try:
                        pipeline = ob.Pipeline(device)
                    except Exception:
                        pipeline = ob.Pipeline()
                        
                    # --- 探测阶段限流修改开始 ---
                    config = ob.Config()
                    try:
                        profile_list = pipeline.get_stream_profile_list(ob.OBSensorType.COLOR_SENSOR)
                        color_profile = profile_list.get_video_stream_profile(640, 480, ob.OBFormat.RGB, 30)
                        config.enable_stream(color_profile)
                    except Exception:
                        try:
                            profile_list = pipeline.get_stream_profile_list(ob.OBSensorType.COLOR_SENSOR)
                            config.enable_stream(profile_list.get_default_video_stream_profile())
                        except Exception:
                            pass
                            
                    pipeline.start(config)
                    # --- 探测阶段限流修改结束 ---
                    
                    # [关键修复 3] DaBai DC1 启动极慢，改成 1500ms
                    for _ in range(5):
                        frames = pipeline.wait_for_frames(1500)
                        if frames is not None:
                            color_frame = frames.get_color_frame()
                            if color_frame is not None:
                                camera_info["default_stream_profile"] = {
                                    "stream_type": "color",
                                    "format": "RGB888",
                                    "width": color_frame.get_width(),
                                    "height": color_frame.get_height(),
                                    "fps": 30, # v1.x 默认
                                }
                                break
                    pipeline.stop()
                except Exception as e:
                    logger.warning(f"Error getting stream profile for {sn}: {e}")
                
                found_cameras_info.append(camera_info)
                
        except Exception as e:
            logger.warning(f"Error finding Orbbec cameras: {e}")
        
        return found_cameras_info

    def _configure_capture_settings(self) -> None:
        if not self.is_connected:
            raise DeviceNotConnectedError(f"Cannot validate settings for {self} as it is not connected.")
        
        actual_width, actual_height = 640, 480 # 默认保底值
        try:
            for _ in range(5):
                # [关键修复 3] 增加配置抓取时的超时时间
                frames = self.pipeline.wait_for_frames(1500)
                if frames is not None:
                    color_frame = frames.get_color_frame()
                    if color_frame is not None:
                        actual_width = color_frame.get_width()
                        actual_height = color_frame.get_height()
                        break
        except Exception as e:
            logger.warning(f"Could not read frame during configuration: {e}")

        self.fps = getattr(self, 'fps', 30)
        
        if self.rotation in [cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE]:
            self.width, self.height = actual_height, actual_width
            self.capture_width, self.capture_height = actual_width, actual_height
        else:
            self.width, self.height = actual_width, actual_height
            self.capture_width, self.capture_height = actual_width, actual_height

    def read(self, color_mode: ColorMode | None = None, timeout_ms: int = 500) -> np.ndarray:
        if not self.is_connected:
            raise DeviceNotConnectedError(f"{self} is not connected.")
        
        # 针对 USB 2.0 老相机，强行把读取超时拉长到至少 2000 毫秒
        actual_timeout = max(timeout_ms, 2000)
        
        start_time = time.perf_counter()
        try:
            frames = self.pipeline.wait_for_frames(actual_timeout)
            if frames is None:
                raise RuntimeError(f"{self} read failed: No frames received within {actual_timeout}ms.")
            
            color_frame = frames.get_color_frame()
            if not color_frame:
                raise RuntimeError(f"{self} read failed: No color frame.")
            
            # 获取帧格式（注意：部分设备/后端可能出现“报告 RGB888，但底层实际输出 MJPG”的情况）
            color_format = color_frame.get_format()
            data = color_frame.get_data()
            height = color_frame.get_height()
            width = color_frame.get_width()

            # 某些 Python 绑定会把 get_data() 暴露为 numpy.ndarray（且可能非连续）
            # np.frombuffer(ndarray) 会直接报：ndarray is not C-contiguous
            if isinstance(data, np.ndarray):
                data = np.ascontiguousarray(data)

            # 统一拿到连续的 bytes，避免 np.frombuffer(ndarray) 的 contiguous 限制
            raw_bytes = data.tobytes() if isinstance(data, np.ndarray) else data
            if isinstance(raw_bytes, memoryview):
                raw_bytes = raw_bytes.tobytes()
            expected_rgb_bytes = int(height) * int(width) * 3

            def _looks_like_jpeg(buf: bytes) -> bool:
                return len(buf) >= 3 and buf[0:3] == b"\xff\xd8\xff"

            def _extract_jpeg_bytes(buf: bytes) -> bytes | None:
                start = buf.find(b"\xff\xd8")
                if start < 0:
                    return None
                end = buf.find(b"\xff\xd9", start + 2)
                if end < 0:
                    return None
                return buf[start : end + 2]

            # 关键：不能只用 buffer 长度判断 RGB vs MJPG（存在“长度=H*W*3 但实际是 JPEG”的边界情况）
            use_mjpeg = (
                color_format == ob.OBFormat.MJPG
                or _looks_like_jpeg(raw_bytes)
                or (len(raw_bytes) != expected_rgb_bytes and len(raw_bytes) > 0)
            )

            if not use_mjpeg and len(raw_bytes) == expected_rgb_bytes:
                # 原始 RGB888
                raw = np.frombuffer(raw_bytes, dtype=np.uint8)
                img = raw.reshape((height, width, 3))
                img = np.ascontiguousarray(img).copy()
                try:
                    img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
                except Exception:
                    img = cv2.cvtColor(np.ascontiguousarray(img).copy(), cv2.COLOR_RGB2BGR)
            else:
                # 压缩帧（MJPG）：官方示例使用 `cv2.imdecode(np.asanyarray(frame.get_data()), ...)`
                mjpg = np.asanyarray(data)
                if isinstance(mjpg, np.ndarray):
                    mjpg = np.ascontiguousarray(mjpg)
                img = cv2.imdecode(mjpg, cv2.IMREAD_COLOR)
                if img is None:
                    jpeg_bytes = _extract_jpeg_bytes(raw_bytes)
                    if jpeg_bytes is not None:
                        mjpg2 = np.frombuffer(jpeg_bytes, dtype=np.uint8)
                        img = cv2.imdecode(mjpg2, cv2.IMREAD_COLOR)
                if img is None:
                    # 最后兜底：有些绑定/版本下 buffer 不是“可直接 imdecode 的 ndarray”，退回 bytes 再 decode
                    mjpg3 = np.frombuffer(raw_bytes, dtype=np.uint8)
                    img = cv2.imdecode(mjpg3, cv2.IMREAD_COLOR)
                if img is None:
                    raise RuntimeError(
                        f"{self} read failed: MJPG decode returned None "
                        f"(buf_len={len(raw_bytes)}, expected_rgb_len={expected_rgb_bytes}, fmt={color_format})."
                    )
                img = np.ascontiguousarray(img).copy()
            
            # 应用后处理
            if self.rotation in [cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE]:
                img = np.ascontiguousarray(img).copy()
                try:
                    img = cv2.rotate(img, self.rotation)
                except Exception:
                    img = cv2.rotate(np.ascontiguousarray(img).copy(), self.rotation)

            # 下游（OpenCV/编码/共享内存）常要求 C-contiguous，强制整理一次，避免 “ndarray is not contiguous”
            if not img.flags["C_CONTIGUOUS"]:
                img = np.ascontiguousarray(img)
            
            read_duration_ms = (time.perf_counter() - start_time) * 1e3
            logger.debug(f"{self} read took: {read_duration_ms:.1f}ms")
            
            return img
            
        except Exception as e:
            raise RuntimeError(f"{self} read failed: {e}") from e
    
    
    def read_depth(self, timeout_ms: int = 500) -> np.ndarray:
        if not self.is_connected:
            raise DeviceNotConnectedError(f"{self} is not connected.")
        if not self.use_depth:
            raise RuntimeError(f"Depth stream is not enabled for {self}.")
        
        # [同步修复] 给深度流也增加超时时间保护
        actual_timeout = max(timeout_ms, 2000)
        
        try:
            frames = self.pipeline.wait_for_frames(actual_timeout)
            if frames is None:
                raise RuntimeError(f"{self} read_depth failed: No frames received within {actual_timeout}ms.")
                
            depth_frame = frames.get_depth_frame()
            if not depth_frame:
                raise RuntimeError(f"{self} read_depth failed: No depth frame.")
            
            depth_data = np.asanyarray(depth_frame.get_data())
            try:
                depth_data = depth_data.reshape((depth_frame.get_height(), depth_frame.get_width()))
            except ValueError:
                pass

            depth_map_processed = self._postprocess_image(depth_data, depth_frame=True)
            return depth_map_processed
            
        except Exception as e:
            raise RuntimeError(f"{self} read_depth failed: {e}") from e

    def _postprocess_image(
        self, image: np.ndarray, color_mode: ColorMode | None = None, depth_frame: bool = False
    ) -> np.ndarray:
        # 移除严格的 shape 校验，适应旧相机的非常规输出
        processed_image = image
        if not depth_frame and self.color_mode == ColorMode.BGR:
            try:
                processed_image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
            except cv2.error:
                pass 
        
        if self.rotation in [cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE]:
            processed_image = cv2.rotate(processed_image, self.rotation)
        
        return processed_image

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
                # 用 exception 打出堆栈，便于定位 “ndarray is not C-contiguous” 的真实抛出点
                logger.exception(f"Error reading frame in background thread for {self}: {e}")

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
        
        if self.pipeline is not None:
            try:
                self.pipeline.stop()
            except:
                pass
            self.pipeline = None
        
        if self.device is not None:
            self.device = None
        
        if self.context is not None:
            self.context = None
        
        logger.info(f"{self} disconnected.")