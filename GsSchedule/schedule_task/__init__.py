from datetime import datetime
from gsuid_core.aps import scheduler
from gsuid_core.gss import gss

from ..utils.data import get_all_users_data, get_courses, is_abandoned

@scheduler.scheduled_job('cron', minute='*')
async def schedule_notify_job():
    """每分钟轮询，检查是否有需要提醒的课程"""
    all_users = get_all_users_data()
    now_dt = datetime.now()
    now_ts = now_dt.timestamp()
    
    for user_id, data in all_users.items():
        notify_mins = data.get('notify', 0)
        if not notify_mins or is_abandoned(data, now_ts):
            continue
            
        courses = get_courses(data, now_ts)
        if not courses: continue
            
        for c in courses:
            c_start = datetime.strptime(c['startTime'], '%H:%M').replace(
                year=now_dt.year, month=now_dt.month, day=now_dt.day
            )
            diff = (c_start - now_dt).total_seconds() / 60
            
            # 仅在刚刚进入提醒区间的一分钟内触发发送
            if 0 < diff <= notify_mins and diff > (notify_mins - 1): 
                note = data.get('notes', {}).get(c['name'], '')
                note_str = f"\n备注：{note}" if note else ""
                msg = f"🔔 课程提醒：\n「{c['name']}」将在 {notify_mins} 分钟后（{c['startTime']}）开始！上课地点：{c.get('location', '未知')}{note_str}"
                
                # 向所有激活的bot尝试私信推送
                for bot_id, bot in gss.active_bot.items():
                    await bot.target_send(msg, 'direct', target_id=str(user_id), bot_id=bot_id)