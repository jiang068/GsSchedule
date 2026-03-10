from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event
from datetime import datetime

from ..utils.data import get_schedule_data, get_courses, get_group_users, set_nickname, get_week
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
    # r_type: 0本周, 1学期, 2今日
    r_type = 2 if type_arg == '2' else (1 if type_arg == '1' else 0)
    names = {0: '本周', 1: '本学期', 2: '今日'}
    
    results = []
    current_ts = datetime.now().timestamp()
    
    for uid in uids:
        data = get_schedule_data(uid)
        if not data: continue
        
        all_courses = data.get('courses', [])
        semester_start = data.get('semesterStart', 0)
        curr_week = get_week(semester_start, current_ts)
        
        # 如果学期还没开始或已结束（针对非学期榜），跳过
        if r_type != 1 and curr_week <= 0:
            continue

        total_seconds = 0
        
        # --- 核心计算逻辑修正 ---
        if r_type == 2:
            # 今日排行：直接使用 get_courses 获取今天的课
            courses = get_courses(data, current_ts)
            if isinstance(courses, list):
                for c in courses:
                    start_dt = datetime.strptime(c['startTime'], '%H:%M')
                    end_dt = datetime.strptime(c['endTime'], '%H:%M')
                    total_seconds += (end_dt - start_dt).total_seconds()
                    
        elif r_type == 0:
            # 本周排行：遍历所有课程，只要包含当前周，就累加
            for c in all_courses:
                if curr_week in c.get('weeks', []):
                    start_dt = datetime.strptime(c['startTime'], '%H:%M')
                    end_dt = datetime.strptime(c['endTime'], '%H:%M')
                    total_seconds += (end_dt - start_dt).total_seconds()
                    
        elif r_type == 1:
            # 学期排行：遍历所有课程，时长 * 上课周数
            for c in all_courses:
                start_dt = datetime.strptime(c['startTime'], '%H:%M')
                end_dt = datetime.strptime(c['endTime'], '%H:%M')
                duration = (end_dt - start_dt).total_seconds()
                total_seconds += duration * len(c.get('weeks', []))

        if total_seconds > 0:
            results.append({
                'uid': str(uid), 
                'nickname': data.get('nickname', str(uid)), 
                'total': total_seconds
            })
            
    if not results: 
        return await bot.send(f"{names[r_type]}本群没人上课，大家都好闲呀～")
        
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