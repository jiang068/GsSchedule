# GsSchedule 课程表插件

一个 GsCore 的课程表管理插件，支持用户导入自己的课表，并在群组中生成排版精美的“群友在上什么课”长图。

参考自：[BobLiu0518/BLBot](https://github.com/BobLiu0518/BLBot)

## 依赖安装
在 gscore 根目录运行:
```bash
uv add icalendar python-dateutil httpx Pillow
# 或
uv pip install icalendar python-dateutil httpx Pillow
```  
安装依赖，然后重启 GsCore 即可。

## 支持的命令 (前缀: 课表 / schedule)
【基础查询】
· sc查 [今天/明天/昨天] : 查自己课表
· sc查 @群友 : 查指定群友课表
· sc群友课表 : (群内)查看群友上课状态长图
· sc排行 [0/1/2] : (群内)卷王榜 (0本周/1本学期/2今日)

【课表导入】
· sc set : 查看导入支持说明
· sc导入wakeup [口令] : 导入 WakeUp 课表
· sc导入ics [链接] : 导入 ICS 日历文件
· (也支持直接向Bot发送 WakeUp 的分享文本)

【群组共享】
· sc共享课表 : 允许本群显示你的课表
· sc隐藏课表 : 取消本群显示你的课表

【个人设置】
· sc提醒 [分钟数] : 开启课前私信提醒 (0或disable为关闭)
· sc备注 [课程名] [内容] : 给指定课程加备注 (内容留空为删除)
· sc翘课 : 切换今日翘课状态 (长图里会标明)
· sc删除 : 清空自己的课表数据

---