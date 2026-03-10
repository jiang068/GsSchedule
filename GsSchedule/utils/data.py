import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional, List, Union

from gsuid_core.data_store import get_res_path

DATA_DIR = get_res_path('GsSchedule')
DATA_DIR.mkdir(parents=True, exist_ok=True)

def _get_file(user_id: Union[str, int]) -> Path:
    return DATA_DIR / f"{user_id}.json"

def get_schedule_data(user_id: Union[str, int, dict]) -> Optional[Dict]:
    if isinstance(user_id, dict): return user_id 
    file = _get_file(user_id)
    if not file.exists(): return None
    with open(file, 'r', encoding='utf-8') as f:
        try: return json.load(f)
        except json.JSONDecodeError: return None

def get_all_users_data() -> Dict[str, Dict]:
    all_data = {}
    for file in DATA_DIR.glob('*.json'):
        user_id = file.stem
        with open(file, 'r', encoding='utf-8') as f:
            try: all_data[user_id] = json.load(f)
            except: pass
    return all_data

def get_group_users(group_id: str) -> List[str]:
    uids = []
    all_data = get_all_users_data()
    for uid, data in all_data.items():
        if group_id in data.get('groups', []):
            uids.append(uid)
    return uids

# 【新增核心】：将用户昵称持久化缓存
def set_nickname(user_id: Union[str, int], nickname: str):
    if not nickname: return
    data = get_schedule_data(user_id)
    if not data: return
    if data.get('nickname') != nickname:
        data['nickname'] = nickname
        with open(_get_file(user_id), 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)

def save_schedule_data(user_id: Union[str, int], name: str, semester_start: int, courses: list, clear: bool = False, group_id: str = None):
    file = _get_file(user_id)
    if clear:
        if file.exists(): file.unlink()
        return

    courses.sort(key=lambda x: x.get('startTime', '00:00'))
    data = get_schedule_data(user_id) or {}
    
    groups = data.get('groups', [])
    if group_id and group_id not in groups:
        groups.append(group_id)
        
    data.update({
        'name': name or '未知课表',
        'semesterStart': semester_start or 0,
        'courses': courses,
        'timezone': 'Asia/Shanghai',
        'groups': groups
    })
    with open(file, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def bind_group(user_id: Union[str, int], group_id: str, unbind: bool = False) -> bool:
    data = get_schedule_data(user_id)
    if not data: return False
    groups = data.get('groups', [])
    if unbind:
        if group_id in groups: groups.remove(group_id)
    else:
        if group_id not in groups: groups.append(group_id)
    data['groups'] = groups
    with open(_get_file(user_id), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    return True

# 【修复Bug】：自动解析传入的是字符串ID还是字典，完美解决 getattr 报错
def is_abandoned(user_data_or_id: Union[str, int, Dict], timestamp: Optional[float] = None) -> bool:
    data = get_schedule_data(user_data_or_id)
    if not data: return False
    abandoned_date = data.get('abandoned')
    if not abandoned_date: return False
    target_date = datetime.fromtimestamp(timestamp) if timestamp else datetime.now()
    return target_date.strftime('%Y/%m/%d') == abandoned_date

def set_abandoned(user_id: Union[str, int], abandoned: bool):
    data = get_schedule_data(user_id)
    if not data: return
    data['abandoned'] = datetime.now().strftime('%Y/%m/%d') if abandoned else None
    with open(_get_file(user_id), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def set_note(user_id: Union[str, int], course_name: str, note: str) -> str:
    data = get_schedule_data(user_id)
    if not data: return "未导入课表！"
    notes = data.get('notes', {})
    matched_course = next((c['name'] for c in data.get('courses', []) if course_name in c['name']), None)
    if not matched_course: return f"未找到名为 {course_name} 的课程。"
    if note:
        notes[matched_course] = note
        msg = f"已设置课程 {matched_course} 的备注～"
    else:
        notes.pop(matched_course, None)
        msg = f"已清除课程 {matched_course} 的备注～"
    data['notes'] = notes
    with open(_get_file(user_id), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    return msg

def set_notify(user_id: Union[str, int], notify_time: int):
    data = get_schedule_data(user_id)
    if not data: return
    data['notify'] = notify_time
    with open(_get_file(user_id), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def get_week(semester_start: int, current_ts: float) -> int:
    if not semester_start or current_ts < semester_start: return -1
    start_dt = datetime.fromtimestamp(semester_start)
    start_monday = start_dt - timedelta(days=start_dt.weekday())
    current_dt = datetime.fromtimestamp(current_ts)
    current_monday = current_dt - timedelta(days=current_dt.weekday())
    return ((current_monday - start_monday).days // 7) + 1

def get_courses(user_data_or_id: Union[str, int, Dict], timestamp: float = None) -> Union[List[Dict], bool]:
    data = get_schedule_data(user_data_or_id)
    if not data: return False
    timestamp = timestamp or time.time()
    week = get_week(data['semesterStart'], timestamp)
    target_dt = datetime.fromtimestamp(timestamp)
    weekday = str(target_dt.weekday() + 1)
    courses = [c for c in data.get('courses', []) if week in c.get('weeks', []) and c.get('day') == weekday]
    if courses: return courses
    all_courses = data.get('courses', [])
    max_week = max([max(c.get('weeks', [0])) for c in all_courses]) if all_courses else 0
    if week > max_week: return False
    return []