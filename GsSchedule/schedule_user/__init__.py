import re
from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event
from datetime import datetime, timedelta

from ..utils.data import (
    get_schedule_data, 
    save_schedule_data, 
    set_abandoned, 
    is_abandoned, 
    get_courses, 
    set_note, 
    set_notify, 
    bind_group, 
    set_nickname
)
from ..schedule_parser import parse_wakeup, parse_ics, parse_xiaoai

sv_schedule_user = SV('个人课表管理')

# 自动缓存发送者的最新昵称
def _try_cache_nickname(ev: Event):
    if ev.sender and isinstance(ev.sender, dict):
        set_nickname(ev.user_id, ev.sender.get('nickname', ev.user_id))

@sv_schedule_user.on_command('课表', block=True)
@sv_schedule_user.on_command('查', block=True)
async def check_schedule(bot: Bot, ev: Event):
    # 1. 尝试缓存当前指令发送者的昵称
    _try_cache_nickname(ev)
    
    # 2. 确定查询目标（是艾特的群友还是自己）
    target_id = ev.at if ev.at else ev.user_id
    
    # 3. 获取目标用户的课表数据
    data = get_schedule_data(target_id)
    if not data:
        return await bot.send(f'用户 {target_id} 尚未配置课程表哦…')
    
    # 获取课表主人的真实昵称
    nickname = data.get('nickname', str(target_id))
    
    # 4. 解析日期参数
    time_str = ev.text.strip()
    target_date = datetime.now()
    date_title = "今日"
    
    # --- 增强的日期解析逻辑 ---
    if not time_str or time_str == "今天":
        pass
    elif time_str in ['明天', 'tmr', 'tomorrow']:
        target_date += timedelta(days=1)
        date_title = "明天"
    elif time_str == '昨天':
        target_date -= timedelta(days=1)
        date_title = "昨天"
    # 匹配 20260317 格式
    elif re.match(r'^\d{8}$', time_str):
        try:
            target_date = datetime.strptime(time_str, '%Y%m%d')
            date_title = target_date.strftime('%Y/%m/%d')
        except ValueError:
            return await bot.send('日期无效，请检查月份或天数是否正确（如：20260317）。')
    # 匹配 2026-03-17 或 2026/03/17 格式
    elif re.match(r'^\d{4}[-/]\d{1,2}[-/]\d{1,2}$', time_str):
        try:
            sep = '-' if '-' in time_str else '/'
            target_date = datetime.strptime(time_str, f'%Y{sep}%m{sep}%d')
            date_title = target_date.strftime('%Y/%m/%d')
        except ValueError:
            return await bot.send('日期无效，请按照 YYYY-MM-DD 格式输入。')
    elif time_str:
        # 如果输了奇怪的东西但不是日期
        return await bot.send('未能识别日期。支持：今天/明天/昨天 或 20260317。')

    # 5. 获取课程
    courses = get_courses(data, target_date.timestamp())
    date_str = target_date.strftime('%Y/%m/%d')
    
    # 6. 返回结果
    if courses is False:
        return await bot.send(f'{nickname} 的课程表在 {date_str} 已失效（学期已结束）。')
    elif not courses:
        return await bot.send(f'{nickname} {date_str} ({date_title}) 无课～')
        
    result = [f'{nickname} {date_str} 课程：']
    for course in courses:
        result.append(f"{course['startTime']}~{course['endTime']} {course['name']}")
    await bot.send('\n'.join(result))

@sv_schedule_user.on_command('set', block=True)
async def set_schedule(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    msg = (
        "目前支持导入：\n"
        "sc 导入wakeup [WakeUp分享口令]\n"
        "sc 导入ics [ICS日历文件链接]\n"
        "或者直接向Bot发送 WakeUp 的分享文本~"
    )
    await bot.send(msg)

@sv_schedule_user.on_regex(r'^这是来自「WakeUp课程表」的课表分享.*分享口令为「(.+)」$')
@sv_schedule_user.on_command('导入wakeup', block=True)
async def set_wakeup(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    code = ev.text.strip() or (ev.match_results[0] if ev.match_results else "")
    if not code: return await bot.send("请提供 WakeUp 分享口令！")
    try:
        name, start, courses = await parse_wakeup(code)
        gid = ev.group_id if ev.user_type == 'group' else None
        save_schedule_data(ev.user_id, name, start, courses, group_id=gid)
        await bot.send(f"成功读取课程表：{name}")
    except Exception as e:
        await bot.send(f"WakeUp课表解析失败：{str(e)}")

@sv_schedule_user.on_command('导入ics', block=True)
async def set_ics(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    link = ev.text.strip()
    if not link: return await bot.send("请提供 ICS 链接！")
    try:
        name, start, courses = await parse_ics(link)
        gid = ev.group_id if ev.user_type == 'group' else None
        save_schedule_data(ev.user_id, name, start, courses, group_id=gid)
        await bot.send(f"成功读取课程表：{name}")
    except Exception as e:
        await bot.send(f"ICS 解析失败：{str(e)}")

@sv_schedule_user.on_regex(r'^https:\/\/i\.ai\.mi\.com\/h5\/precache\/ai-schedule\/#\/import_schedule\?linkToken=.+$')
@sv_schedule_user.on_command('导入小爱', block=True)
async def set_xiaoai(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    link = ev.text.strip() or (ev.match_results[0] if ev.match_results else "")
    if not link: return await bot.send("请提供小爱课表分享链接！")
    try:
        name, start, courses = await parse_xiaoai(link)
        gid = ev.group_id if ev.user_type == 'group' else None
        save_schedule_data(ev.user_id, name, start, courses, group_id=gid)
        await bot.send(f"成功读取课程表：{name}")
    except Exception as e:
        await bot.send(f"小爱课表解析失败：{str(e)}")

@sv_schedule_user.on_command('共享课表', block=True)
async def share_schedule(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    if ev.user_type != 'group':
        return await bot.send('请在群聊中使用该指令哦~')
    if bind_group(ev.user_id, ev.group_id):
        await bot.send('已允许本群查看你的课表！')
    else:
        await bot.send('你还没有导入过课表哦，请先使用 sc set 导入~')

@sv_schedule_user.on_command('隐藏课表', block=True)
async def hide_schedule(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    if ev.user_type != 'group':
        return await bot.send('请在群聊中使用该指令哦~')
    if bind_group(ev.user_id, ev.group_id, unbind=True):
        await bot.send('已取消本群查看你的课表权限！')
    else:
        await bot.send('你还没有导入过课表哦~')

@sv_schedule_user.on_command('abandon', block=True)
@sv_schedule_user.on_command('翘课', block=True)
async def abandon_course(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    data = get_schedule_data(ev.user_id)
    if not data: return await bot.send('尚未导入课表数据，无法设置翘课哦，请先用 sc set 导入～')
    abandoned = not is_abandoned(data)
    set_abandoned(ev.user_id, abandoned)
    await bot.send('已设置今日翘课～' if abandoned else '已取消今日翘课～')

@sv_schedule_user.on_command('del', block=True)
@sv_schedule_user.on_command('删除', block=True)
async def del_course(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    data = get_schedule_data(ev.user_id)
    if not data: return await bot.send('未储存课程表信息…')
    save_schedule_data(ev.user_id, "", 0, [], clear=True)
    await bot.send(f"删除课表 {data.get('name', '')} 信息成功。")

@sv_schedule_user.on_command('note', block=True)
@sv_schedule_user.on_command('备注', block=True)
async def course_note(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    args = ev.text.split(' ', 1)
    if not ev.text.strip():
        return await bot.send("请使用：sc备注 [课程名] [备注内容] （内容留空则为删除备注）")
    course_name = args[0]
    note = args[1] if len(args) > 1 else ""
    result = set_note(ev.user_id, course_name, note)
    await bot.send(result)

@sv_schedule_user.on_command('notify', block=True)
@sv_schedule_user.on_command('提醒', block=True)
async def course_notify(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    arg = ev.text.strip()
    notify_time = 15 
    if arg.isdigit():
        notify_time = int(arg)
        if notify_time < 0 or notify_time > 60:
            return await bot.send('通知时间只能在 0~60 分钟内哦…')
    elif arg in ['disable', '关闭']:
        notify_time = 0
    
    set_notify(ev.user_id, notify_time)
    if notify_time:
        await bot.send(f'已启用课程订阅，将在课程开始前 {notify_time} 分钟进行提醒～')
    else:
        await bot.send('已禁用课程订阅～')

@sv_schedule_user.on_command('帮助', block=True)
async def schedule_help(bot: Bot, ev: Event):
    help_msg = (
        "📚 GsSchedule 课程表帮助\n"
        "─────────────────\n"
        "【基础查询】\n"
        "· sc查 [日期] : 查自己课表（支持 今天/明天 或 20260317）\n"
        "· sc查 @群友 [日期] : 查指定群友课表\n"
        "· sc群友课表 : (群内)查看群友上课状态长图\n"
        "· sc排行 [0/1/2] : (群内)卷王榜 (0本周/1本学期/2今日)\n"
        "\n"
        "【课表导入】\n"
        "· sc set : 查看导入支持说明\n"
        "· sc导入wakeup [口令] : 导入 WakeUp 课表\n"
        "· sc导入ics [链接] : 导入 ICS 日历文件\n"
        "· (也支持直接向Bot发送 WakeUp 的分享文本)\n"
        "\n"
        "【群组共享】\n"
        "· sc共享课表 : 允许本群显示你的课表\n"
        "· sc隐藏课表 : 取消本群显示你的课表\n"
        "\n"
        "【个人设置】\n"
        "· sc提醒 [分钟数] : 开启课前私信提醒 (0或disable为关闭)\n"
        "· sc备注 [课程名] [内容] : 给指定课程加备注 (内容留空为删除)\n"
        "· sc翘课 : 切换今日翘课状态 (长图里会标明)\n"
        "· sc删除 : 清空自己的课表数据"
    )
    await bot.send(help_msg)