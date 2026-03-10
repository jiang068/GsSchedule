from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event
from datetime import datetime

from ..utils.data import get_schedule_data, get_courses, get_group_users, set_nickname
from ..utils.draw import draw_everyone_schedule, draw_rank_list

sv_schedule_group = SV('群组课表互动')

def _try_cache_nickname(ev: Event):
    if ev.sender and isinstance(ev.sender, dict):
        set_nickname(ev.user_id, ev.sender.get('nickname', ev.user_id))

@sv_schedule_group.on_command('everyone', block=True)
@sv_schedule_group.on_command('群友课表', block=True)
async def everyone_schedule(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    if ev.user_type != 'group':
        return await bot.send('该功能仅限群聊使用哦～')
    
    uids = get_group_users(ev.group_id)
    if not uids:
        return await bot.send("本群还没有人导入过课表哦…\n请发送【sc导入xxx】或【sc共享课表】参与！")
        
    img_bytes = await draw_everyone_schedule(uids, ev.group_id)
    if img_bytes:
        await bot.send(img_bytes)
    else:
        await bot.send("生成失败，可能数据异常。")

@sv_schedule_group.on_command('rank', block=True)
@sv_schedule_group.on_command('排行', block=True)
async def rank_schedule(bot: Bot, ev: Event):
    _try_cache_nickname(ev)
    if ev.user_type != 'group':
        return await bot.send('该功能仅限群聊使用哦～')
    
    uids = get_group_users(ev.group_id)
    if not uids:
        return await bot.send("本群还没有人导入或共享过课表哦…")
        
    type_arg = ev.text.strip()
    r_type = 2 if type_arg == '2' else (1 if type_arg == '1' else 0)
    names = {0: '本周', 1: '本学期', 2: '今日'}
    
    results = []
    current_ts = datetime.now().timestamp()
    
    for uid in uids:
        data = get_schedule_data(uid)
        if not data: continue
        
        # 排行榜计算时长
        courses = get_courses(data, current_ts) if r_type in [0, 2] else data.get('courses', [])
        if courses is False: continue 
            
        total_seconds = 0
        for c in courses:
            start_dt = datetime.strptime(c['startTime'], '%H:%M')
            end_dt = datetime.strptime(c['endTime'], '%H:%M')
            duration = (end_dt - start_dt).total_seconds()
            
            if r_type == 1:
                total_seconds += duration * len(c.get('weeks', []))
            elif r_type == 0:
                total_seconds += duration
            elif r_type == 2:
                if c['day'] == str(datetime.now().weekday() + 1):
                    total_seconds += duration

        if total_seconds > 0:
            results.append({'uid': str(uid), 'nickname': data.get('nickname', str(uid)), 'total': total_seconds})
            
    if not results: 
        return await bot.send(f"{names[r_type]}本群没人有课哦…")
        
    # 排序并取前10名
    results.sort(key=lambda x: x['total'], reverse=True)
    results = results[:10]
    
    title_text = f"群 {names[r_type]}课程时长榜"
    
    # 调用图片渲染引擎
    img_bytes = await draw_rank_list(results, title_text)
    if img_bytes:
        await bot.send(img_bytes)
    else:
        await bot.send("排行图片生成失败。")