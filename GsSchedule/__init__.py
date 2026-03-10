from gsuid_core.sv import Plugins

# 注册插件，默认前缀设为 sc（用户可在网页端配置文件中自行修改）
Plugins(name="GsSchedule", prefix=['sc'])

# 自动加载所有子模块的服务与指令
from .schedule_user import *
from .schedule_everyone import *
from .schedule_task import *