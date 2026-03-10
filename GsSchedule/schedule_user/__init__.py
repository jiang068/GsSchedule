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
from ..utils.draw import draw_help_card

sv_schedule_user = SV('个人课表管理')

# 自动缓存发送者的最新昵称
def _try_cache_nickname(ev: Event):
    if ev.sender and isinstance(ev.sender, dict):
        set_nickname(ev.user_id, ev.sender.get('nickname', ev.user_id))

@sv_schedule_user.on_command('课表', block=True)
@sv_schedule_user.on_command('查', block=True)
async def check_schedule(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    target_id = ev.at if ev.at else ev.user_id
    data = get_schedule_data(target_id)
    if not data:
        return await bot.send(f'用户 {target_id} 尚未配置课程表哦…')
    nickname = data.get('nickname', str(target_id))
    time_str = ev.text.strip()
    target_date = datetime.now()
    date_title = "今日"
    if not time_str or time_str == "今天": pass
    elif time_str in ['明天', 'tmr', 'tomorrow']: target_date += timedelta(days=1); date_title = "明天"
    elif time_str == '昨天': target_date -= timedelta(days=1); date_title = "昨天"
    elif re.match(r'^\d{8}$', time_str):
        try: target_date = datetime.strptime(time_str, '%Y%m%d'); date_title = target_date.strftime('%Y/%m/%d')
        except ValueError: return await bot.send('日期无效。')
    elif re.match(r'^\d{4}[-/]\d{1,2}[-/]\d{1,2}$', time_str):
        try:
            sep = '-' if '-' in time_str else '/'
            target_date = datetime.strptime(time_str, f'%Y{sep}%m{sep}%d'); date_title = target_date.strftime('%Y/%m/%d')
        except ValueError: return await bot.send('日期无效。')
    courses = get_courses(data, target_date.timestamp())
    date_str = target_date.strftime('%Y/%m/%d')
    if courses is False: return await bot.send(f'{nickname} 的课程表在该日期已失效。')
    elif not courses: return await bot.send(f'{nickname} {date_str} ({date_title}) 无课～')
    result = [f'{nickname} {date_str} 课程：']
    for course in courses: result.append(f"{course['startTime']}~{course['endTime']} {course['name']}")
    await bot.send('\n'.join(result))

@sv_schedule_user.on_command('set', block=True)
async def set_schedule(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    msg = ("目前支持导入：\nsc 导入wakeup [ WakeUp分享口令 ]\nsc 导入ics [ ICS日历文件链接 ]\n或者直接向Bot发送 WakeUp 的分享文本~")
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
    except Exception as e: await bot.send(f"WakeUp课表解析失败：{str(e)}")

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
    except Exception as e: await bot.send(f"ICS 解析失败：{str(e)}")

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
    except Exception as e: await bot.send(f"小爱课表解析失败：{str(e)}")

@sv_schedule_user.on_command('共享课表', block=True)
async def share_schedule(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    if ev.user_type != 'group': return await bot.send('请在群聊中使用该指令哦~')
    if bind_group(ev.user_id, ev.group_id): await bot.send('已允许本群查看你的课表状态！')
    else: await bot.send('你还没有导入过课表哦，请先使用 sc set 导入~')

@sv_schedule_user.on_command('隐藏课表', block=True)
async def hide_schedule(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    if ev.user_type != 'group': return await bot.send('请在群聊中使用该指令哦~')
    if bind_group(ev.user_id, ev.group_id, unbind=True): await bot.send('已取消本群查看你的课表权限！')
    else: await bot.send('你还没有导入过课表哦~')

@sv_schedule_user.on_command('翘课', block=True)
async def abandon_course(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    data = get_schedule_data(ev.user_id)
    if not data: return await bot.send('本学期课程已结束')
    abd = not is_abandoned(data)
    set_abandoned(ev.user_id, abd)
    await bot.send('已设置今日翘课～' if abd else '已取消今日翘课～')

@sv_schedule_user.on_command('删除', block=True)
async def del_course(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    save_schedule_data(ev.user_id, "", 0, [], clear=True)
    await bot.send(f"删除课表信息成功。")

@sv_schedule_user.on_command('备注', block=True)
async def course_note(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    args = ev.text.split(' ', 1)
    if not ev.text.strip(): return await bot.send("请使用：sc备注 [ 课程名 ] [ 备注内容 ]")
    await bot.send(set_note(ev.user_id, args[0], args[1] if len(args) > 1 else ""))

@sv_schedule_user.on_command('提醒', block=True)
async def course_notify(bot: Bot, ev: Event):
    _try_cache_nickname(ev); arg = ev.text.strip()
    ntime = int(arg) if arg.isdigit() else (0 if arg in ['disable', '关闭'] else 15)
    set_notify(ev.user_id, ntime)
    if ntime: await bot.send(f'已启用私信提醒，将在课前 {ntime} 分钟通知～')
    else: await bot.send('已禁用私信提醒～')

@sv_schedule_user.on_command('帮助', block=True)
async def schedule_help(bot: Bot, ev: Event):
    """发送图片版帮助菜单"""
    _try_cache_nickname(ev)
    # 调用新的图片渲染引擎
    img_bytes = await draw_help_card()
    if img_bytes:
        await bot.send(img_bytes)
    else:
        await bot.send("帮助图片生成失败。")