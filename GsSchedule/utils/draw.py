import io
import os
import time
import asyncio
import httpx
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont

from gsuid_core.data_store import get_res_path
from .data import get_courses, is_abandoned, get_schedule_data

# 全平台中文字体自适应加载器
def get_fallback_font(size: int) -> ImageFont.FreeTypeFont:
    # 1. 优先尝试 GsCore 默认配置的字体库
    default_path = get_res_path('font') / 'simhei.ttf'
    if default_path.exists():
        try:
            return ImageFont.truetype(str(default_path), size)
        except: pass

    # 2. 扫描 Windows, Linux, macOS 常见自带中文字体
    system_fonts = [
        # Windows
        "msyh.ttc", "simhei.ttf", "simsun.ttc", "simsun.ttf",
        # Linux
        "/usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
        # macOS
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/Library/Fonts/Arial Unicode.ttf"
    ]
    
    for font in system_fonts:
        try:
            return ImageFont.truetype(font, size)
        except OSError:
            continue
            
    return ImageFont.load_default()

# 异步获取QQ头像并裁剪为圆形
async def fetch_avatar(uid: str) -> Image.Image:
    url = f"http://q1.qlogo.cn/g?b=qq&nk={uid}&s=100"
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
                img = img.resize((80, 80), Image.Resampling.LANCZOS)
                
                mask = Image.new("L", (80, 80), 0)
                draw_mask = ImageDraw.Draw(mask)
                draw_mask.ellipse((0, 0, 80, 80), fill=255)
                
                circle_img = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
                circle_img.paste(img, (0, 0), mask)
                return circle_img
    except Exception:
        pass
    
    fallback = Image.new("RGBA", (80, 80), (220, 220, 220, 255))
    mask = Image.new("L", (80, 80), 0)
    draw_mask = ImageDraw.Draw(mask)
    draw_mask.ellipse((0, 0, 80, 80), fill=255)
    circle_fallback = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
    circle_fallback.paste(fallback, (0, 0), mask)
    return circle_fallback

async def draw_everyone_schedule(uids: list, group_id: str, name_map: dict = None) -> bytes:
    if name_map is None: name_map = {}
    results = []
    current_ts = time.time()
    now_dt = datetime.now()
    time_str = now_dt.strftime('%H:%M')
    
    status_map = ['分身中', '进行中', '翘课中', '下一节', '已结束', '无课程']
    
    for uid in uids:
        data = get_schedule_data(uid)
        if not data: continue
        nickname = data.get('nickname') or name_map.get(str(uid), str(uid))
        
        today_courses = get_courses(data, current_ts)
        
        if today_courses is False:
            results.append({
                'user_id': uid, 'nickname': nickname, 'type': 5, 'mainDesc': '本学期已结束',
                'subDesc': '可以好好休息或更新课表啦', 'order': 999, 'subOrder': 0
            })
            continue
            
        if not today_courses:
            results.append({
                'user_id': uid, 'nickname': nickname, 'type': 5, 'mainDesc': '今日无课程',
                'subDesc': '可以好好休息啦', 'order': 999, 'subOrder': 0
            })
            continue
            
        now_courses = []
        future_course = None
        
        for course in today_courses:
            if time_str < course['startTime']:
                future_course = course
                break
            elif course['startTime'] <= time_str < course['endTime']:
                now_courses.append(course)
                
        if now_courses:
            c = now_courses[0]
            dt_end = datetime.strptime(c['endTime'], '%H:%M')
            dt_now = datetime.strptime(time_str, '%H:%M')
            remain = int((dt_end - dt_now).total_seconds() / 60)
            
            _type = 2 if is_abandoned(data, current_ts) else 1
            if len(now_courses) > 1:
                _type = 0
                c['name'] = " / ".join([x['name'] for x in now_courses])
                
            results.append({
                'user_id': uid, 'nickname': nickname, 'type': _type, 'mainDesc': c['name'],
                'subDesc': f"{c['startTime']}-{c['endTime']} (剩余 {remain} 分钟)",
                'order': remain, 'subOrder': c['startTime']
            })
        elif future_course:
            dt_start = datetime.strptime(future_course['startTime'], '%H:%M')
            dt_now = datetime.strptime(time_str, '%H:%M')
            remain_min = int((dt_start - dt_now).total_seconds() / 60)
            remain_text = f"{remain_min // 60} 小时" if remain_min > 60 else f"{remain_min} 分钟"
            
            results.append({
                'user_id': uid, 'nickname': nickname, 'type': 3, 'mainDesc': future_course['name'],
                'subDesc': f"{future_course['startTime']}-{future_course['endTime']} ({remain_text}后开始)",
                'order': remain_min, 'subOrder': future_course['endTime']
            })
        else:
            total_sec = 0
            for c in today_courses:
                dt_s = datetime.strptime(c['startTime'], '%H:%M')
                dt_e = datetime.strptime(c['endTime'], '%H:%M')
                total_sec += (dt_e - dt_s).total_seconds()
            total_hours = round(total_sec / 3600, 1)
            
            results.append({
                'user_id': uid, 'nickname': nickname, 'type': 4, 'mainDesc': '今日课程已上完',
                'subDesc': f'共计 {total_hours} 小时', 'order': 888, 'subOrder': 0
            })

    if not results: return None
        
    results.sort(key=lambda x: (x['type'], x['order']))
    
    # 异步并发获取所有头像
    tasks = [fetch_avatar(res['user_id']) for res in results]
    avatars = await asyncio.gather(*tasks)
    
    # ---- 画图准备 ----
    card_height = 110
    img_width = 800
    img_height = 250 + len(results) * card_height
    
    # 主画布与透明叠加层（用于绘制半透明图形）
    img = Image.new("RGBA", (img_width, img_height), "#FFFFFF")
    overlay = Image.new("RGBA", (img_width, img_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw_ov = ImageDraw.Draw(overlay)
    
    # 加载自适应跨平台字体
    font_title = get_fallback_font(46)
    font_name = get_fallback_font(32)
    font_status = get_fallback_font(20)
    font_main = get_fallback_font(22)
    font_sub = get_fallback_font(16)
    
    colors = ['#3949AB', '#B13333', '#DB6F2D', '#3949AB', '#379151', '#7F7F7F']
    theme_green = '#00897B'
    
    # 1. 画角落装饰 (左上 & 右下)
    draw.rectangle([20, 20, 100, 45], fill=theme_green)
    draw.rectangle([20, 20, 45, 100], fill=theme_green)
    draw.rectangle([img_width-100, img_height-45, img_width-20, img_height-20], fill=theme_green)
    draw.rectangle([img_width-45, img_height-100, img_width-20, img_height-20], fill=theme_green)
    
    # 2. 画标题及半透明下划线
    title_text = "“群友在上什么课?”"
    title_bbox = draw.textbbox((0, 0), title_text, font=font_title)
    title_w = title_bbox[2] - title_bbox[0]
    title_x = (img_width - title_w) // 2
    draw.text((title_x, 60), title_text, fill='black', font=font_title)
    
    draw_ov.rectangle([title_x - 10, 110, title_x + title_w + 10, 125], fill=(0, 137, 123, 100))
    
    # 3. 画群友列表
    current_y = 170
    for i, res in enumerate(results):
        color_hex = colors[res['type']]
        r, g, b = int(color_hex[1:3], 16), int(color_hex[3:5], 16), int(color_hex[5:7], 16)
        
        # 绘制圆形头像
        img.paste(avatars[i], (80, current_y + 5), avatars[i])
        
        # 绘制双箭头装饰 (>> 形)
        arr_y = current_y + 25
        draw_ov.polygon([(175, arr_y), (195, arr_y + 20), (175, arr_y + 40)], fill=(r, g, b, 80))
        draw_ov.polygon([(200, arr_y), (220, arr_y + 20), (200, arr_y + 40)], fill=(r, g, b, 140))
        
        # 绘制昵称
        nick = res['nickname']
        nick_text = f"{nick[:12]}..." if len(nick) > 12 else f"{nick}"
        draw.text((240, current_y), nick_text, fill='#333333', font=font_name)
        
        # 绘制动态宽度的状态框 (垂直居中优化版)
        status_text = status_map[res['type']]
        status_bbox = draw.textbbox((0, 0), status_text, font=font_status)
        status_w = status_bbox[2] - status_bbox[0]
        
        box_x = 240
        box_y = current_y + 45
        box_w = status_w + 16
        box_h = 28 
        draw.rectangle([box_x, box_y, box_x + box_w, box_y + box_h], fill=color_hex)
        
        # 文字渲染在矩形中心点，使用 anchor='mm' 完美居中
        draw.text(
            (box_x + box_w / 2, box_y + box_h / 2), 
            status_text, 
            fill='white', 
            font=font_status, 
            anchor='mm'
        )
        
        # 绘制课程描述与时间
        desc_x = box_x + box_w + 12
        main_desc = res['mainDesc']
        if len(main_desc) > 20: main_desc = main_desc[:19] + "..."
        
        draw.text((desc_x, box_y + 2), main_desc, fill='#444444', font=font_main)
        draw.text((desc_x, box_y + 30), res['subDesc'], fill='#888888', font=font_sub)
        
        current_y += card_height
        
    # 合并透明层
    final_img = Image.alpha_composite(img, overlay).convert("RGB")
    
    # ---- 4. 底部说明 (顺序已修正，防止 draw_final 报错) ----
    draw_final = ImageDraw.Draw(final_img)
    
    sign_text = f"GsSchedule - {now_dt.strftime('%Y/%m/%d %H:%M:%S')}"
    sign_bbox = draw_final.textbbox((0, 0), sign_text, font=font_sub)
    draw_final.text(((img_width - (sign_bbox[2]-sign_bbox[0])) // 2, current_y + 20), sign_text, fill='gray', font=font_sub)
    
    hint_text = "使用 sc帮助 指令查看帮助"
    hint_bbox = draw_final.textbbox((0, 0), hint_text, font=font_sub)
    draw_final.text(((img_width - (hint_bbox[2]-hint_bbox[0])) // 2, current_y + 40), hint_text, fill='gray', font=font_sub)
    
    buf = io.BytesIO()
    final_img.save(buf, format='PNG', quality=95)
    return buf.getvalue()