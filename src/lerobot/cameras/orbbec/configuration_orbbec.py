# # src/lerobot/cameras/orbbec/configuration_orbbec.py
# from dataclasses import dataclass
# from lerobot.cameras.configs import CameraConfig, ColorMode, Cv2Rotation


# @dataclass
# class OrbbecCameraConfig(CameraConfig):
#     """Configuration for an Orbbec camera."""
#     serial_number_or_name: str
#     use_depth: bool = False
#     warmup_s: float = 1.0
#     color_mode: ColorMode = ColorMode.RGB


# from dataclasses import dataclass
# from typing import Literal, Optional
# from lerobot.cameras.configs import CameraConfig, ColorMode, Cv2Rotation

# @CameraConfig.register_subclass("orbbec")  # <--- 就是漏了这顶至关重要的帽子！
# @dataclass
# class OrbbecCameraConfig(CameraConfig):
#     """Configuration for an Orbbec camera."""
    
    
#     serial_number_or_name: str = ""
#     type: Literal["orbbec"] = "orbbec"
#     use_depth: bool = False
#     warmup_s: float = 1.0
#     color_mode: ColorMode = ColorMode.RGB
    
#     rotation: Optional[Cv2Rotation] = None
#     fps: Optional[int] = 30
#     width: Optional[int] = 640
#     height: Optional[int] = 480

from dataclasses import dataclass 
from typing import Literal, Optional 
from lerobot.cameras.configs import CameraConfig, ColorMode, Cv2Rotation 


@CameraConfig.register_subclass("orbbec")  # <--- 就是漏了这顶至关重要的帽子！ 
@dataclass 
class OrbbecCameraConfig(CameraConfig): 
    """Configuration for an Orbbec camera.""" 
    
    
    serial_number_or_name: str = "" 
    type: Literal["orbbec"] = "orbbec" 
    use_depth: bool = False 
    # USB2.0 + 多相机场景下，启动初期更容易出现队列积压/占位帧；默认预热 1s 更稳。
    warmup_s: float = 1.0 
    color_mode: ColorMode = ColorMode.RGB 
    
    rotation: Optional[Cv2Rotation] = None 
    fps: Optional[int] = 30 
    width: Optional[int] = 640 
    height: Optional[int] = 480 
    
    def __post_init__(self):
        # super().__post_init__()
        # 确保类型名称为小写，解决大小写不匹配问题
        if hasattr(self, 'type'):
            self.type = self.type.lower()

