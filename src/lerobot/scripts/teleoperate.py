#!/usr/bin/env python3
"""
遥操作控制脚本 - 只进行遥操作，不录制数据
"""
import logging
import time
from dataclasses import asdict, dataclass

from lerobot.configs import parser
from lerobot.robots.config import RobotConfig
from lerobot.teleoperators.config import TeleoperatorConfig
from lerobot.robots import piper_follower  # 导入 piper_follower 模块
from lerobot.teleoperators import piper_leader  # 导入 piper_leader 模块
from lerobot.robots import make_robot_from_config
from lerobot.teleoperators import make_teleoperator_from_config
from lerobot.utils.control_utils import init_keyboard_listener
from lerobot.utils.robot_utils import busy_wait
from lerobot.utils.utils import init_logging, log_say
from lerobot.utils.visualization_utils import _init_rerun, log_rerun_data


@dataclass
class TeleopConfig:
    robot: RobotConfig
    teleop: TeleoperatorConfig
    display_data: bool = True
    play_sounds: bool = True


@parser.wrap()
def teleoperate(cfg: TeleopConfig):
    init_logging()
    logging.info(asdict(cfg))
    if cfg.display_data:
        _init_rerun(session_name="teleoperation")

    # 创建机器人实例
    robot = make_robot_from_config(cfg.robot)
    # 创建遥操作设备实例
    teleop = make_teleoperator_from_config(cfg.teleop)

    # 连接设备
    robot.connect()
    teleop.connect()

    # 初始化键盘监听器
    listener, events = init_keyboard_listener()

    log_say("开始遥操作 - 按 ESC 键退出", cfg.play_sounds)

    # 遥操作主循环
    fps = 30
    while not events["stop_recording"]:
        start_loop_t = time.perf_counter()

        if events["exit_early"]:
            events["exit_early"] = False
            break

        # 获取观察数据
        observation = robot.get_observation()

        # 获取遥操作动作
        action = teleop.get_action()

        # 发送动作到机器人
        robot.send_action(action)

        # 显示数据
        if cfg.display_data:
            log_rerun_data(observation, action)

        # 控制帧率
        dt_s = time.perf_counter() - start_loop_t
        busy_wait(1 / fps - dt_s)

    log_say("停止遥操作", cfg.play_sounds, blocking=True)

    # 断开连接
    robot.disconnect()
    teleop.disconnect()

    if listener is not None:
        listener.stop()

    log_say("退出", cfg.play_sounds)


if __name__ == "__main__":
    teleoperate()