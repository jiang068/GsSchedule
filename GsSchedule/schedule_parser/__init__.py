import json
import httpx
import base64
import re
from datetime import datetime, timedelta
from dateutil.rrule import rrulestr
from icalendar import Calendar

async def parse_wakeup(code: str):
    match = re.search(r'「([0-9a-zA-Z\-_]+?)」', code)
    code = match.group(1) if match else code
    
    headers = {'version': '280'}
    async with httpx.AsyncClient() as client:
        resp = await client.get(f'https://api.wakeup.fun/share_schedule/get?key={code}', headers=headers)
        raw = resp.json()
        if not raw or not raw.get('data'):
            resp = await client.get(f'https://i.wakeup.fun/share_schedule/get?key={code}', headers=headers)
            raw = resp.json()
            if not raw.get('data'):
                raise ValueError('数据读取失败，可能是分享口令无效或已过期…')
    
    lines = raw['data'].split('\n')
    data = [json.loads(line) for line in lines if line.strip()]
    
    nodes_info = {node['node']: node for node in data[1]}
    course_info = {course['id']: course['courseName'] for course in data[3]}
    
    name = data[2]['tableName']
    semester_start = int(datetime.strptime(data[2]['startDate'].split()[0], '%Y-%m-%d').timestamp())
    
    courses = []
    for c in data[4]:
        weeks = []
        for i in range(c['startWeek'], c['endWeek'] + 1):
            if c['type'] == 0 or (c['type'] % 2 == i % 2):
                weeks.append(i)
                
        if c.get('ownTime'):
            start_time = c['startTime']
            end_time = c['endTime']
        else:
            start_time = nodes_info[c['startNode']]['startTime']
            end_time = nodes_info[c['startNode'] + c['step'] - 1]['endTime']
            
        courses.append({
            'name': course_info[c['id']],
            'weeks': weeks,
            'day': str(c['day']),
            'startTime': start_time,
            'endTime': end_time,
            'location': c.get('room', '')
        })
    return name, semester_start, courses

async def parse_ics(link: str):
    link = link.replace('webcal://', 'https://')
    async with httpx.AsyncClient() as client:
        resp = await client.get(link)
        cal = Calendar.from_ical(resp.content)
        
    name = "ICS 导入课表"
    events = []
    semester_start_dt = None
    
    for component in cal.walk():
        if component.name == "VEVENT":
            start_dt = component.get('dtstart').dt
            if hasattr(start_dt, 'tzinfo') and start_dt.tzinfo is not None:
                 start_dt = start_dt.replace(tzinfo=None)
                 
            if semester_start_dt is None or start_dt < semester_start_dt:
                semester_start_dt = start_dt

            events.append({
                'name': str(component.get('summary')),
                'start': start_dt,
                'end': component.get('dtend').dt.replace(tzinfo=None),
                'rrule': component.get('rrule')
            })
            
    semester_start = semester_start_dt - timedelta(days=semester_start_dt.weekday())
    courses = []
    for e in events:
        instances = []
        if e['rrule']:
            rule = rrulestr(e['rrule'].to_ical().decode('utf-8'), dtstart=e['start'])
            instances = list(rule)[:30] # 防止过长
        else:
            instances = [e['start']]
            
        for inst in instances:
            week = ((inst - semester_start).days // 7) + 1
            courses.append({
                'name': e['name'],
                'weeks': [week],
                'day': str(inst.weekday() + 1),
                'startTime': inst.strftime('%H:%M'),
                'endTime': (inst + (e['end'] - e['start'])).strftime('%H:%M'),
                'location': ''
            })
    return name, int(semester_start.timestamp()), courses

async def parse_xiaoai(link: str):
    match = re.search(r'(?:linkToken|token)=([0-9a-zA-Z\+\/=]+)$', link)
    if not match:
        raise ValueError('这好像不是小爱课表的链接哦…')
    params = base64.b64decode(match.group(1)).decode('utf-8').split('%26')
    token = params[2] if len(params) > 2 else match.group(1)
    
    # TODO: 此处原逻辑依赖 AiSchedule()->getCourseTable(token) 发送请求和解密。
    raise NotImplementedError("小爱课表的核心请求接口缺失，目前请使用 WakeUp 或 ICS 导入~")