import io
import os
import time
import asyncio
import httpx
from pathlib import Path
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from gsuid_core.data_store import get_res_path
from .data import get_courses, is_abandoned, get_schedule_data

# 获取当前插件 assets 目录下的字体文件路径
FONT_FILE = Path(__file__).parent.parent / "assets" / "H7GBKHeavy.TTF"

def get_plugin_font(size: int) -> ImageFont.FreeTypeFont:
    """加载插件内置字体"""
    if FONT_FILE.exists():
        try:
            return ImageFont.truetype(str(FONT_FILE), size)
        except Exception:
            pass
    fallbacks = [str(get_res_path('font') / 'simhei.ttf'), "msyh.ttc"]
    for f in fallbacks:
        try: return ImageFont.truetype(f, size)
        except: continue
    return ImageFont.load_default()

def draw_rounded_rect_with_shadow(draw_obj, image_obj, box, radius, color, shadow_color, shadow_blur=10, shadow_offset=(0, 5)):
    """Pillow 复刻 CSS box-shadow 浮动卡片效果"""
    x, y, w, h = box
    ox, oy = shadow_offset
    
    # 1. 创建阴影蒙版
    shadow_mask = Image.new("L", (w + shadow_blur * 2, h + shadow_blur * 2), 0)
    shadow_draw = ImageDraw.Draw(shadow_mask)
    shadow_draw.rounded_rectangle([shadow_blur, shadow_blur, w + shadow_blur, h + shadow_blur], radius=radius, fill=255)
    
    # 2. 高斯模糊
    shadow_img = shadow_mask.filter(ImageFilter.GaussianBlur(shadow_blur))
    
    # 3. 将阴影贴在 Image 对象上 (注意：此处必须用 image_obj 而不是 draw_obj)
    image_obj.paste(shadow_color, (x + ox - shadow_blur, y + oy - shadow_blur), shadow_img)
    
    # 4. 绘制卡片主体
    draw_obj.rounded_rectangle([x, y, x + w, y + h], radius=radius, fill=color)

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

async def draw_everyone_schedule(uids: list, group_id: str) -> bytes:
    """绘制群友课表长图"""
    results = []
    current_ts = time.time()
    now_dt = datetime.now()
    time_str = now_dt.strftime('%H:%M')
    status_map = ['分身中', '进行中', '翘课中', '下一节', '已结束', '无课程']
    
    for uid in uids:
        data = get_schedule_data(uid)
        if not data: continue
        nickname = data.get('nickname') or str(uid)
        today_courses = get_courses(data, current_ts)
        
        if today_courses is False:
            results.append({'user_id': uid, 'nickname': nickname, 'type': 5, 'mainDesc': '本学期已结束', 'subDesc': '可以休息啦', 'order': 999})
            continue
        if not today_courses:
            results.append({'user_id': uid, 'nickname': nickname, 'type': 5, 'mainDesc': '今日无课程', 'subDesc': '好好休息吧', 'order': 999})
            continue
            
        now_courses, future_course = [], None
        for course in today_courses:
            if time_str < course['startTime']:
                future_course = course; break
            elif course['startTime'] <= time_str < course['endTime']:
                now_courses.append(course)
                
        if now_courses:
            c = now_courses[0]
            remain = int((datetime.strptime(c['endTime'], '%H:%M') - datetime.strptime(time_str, '%H:%M')).total_seconds() / 60)
            _type = 2 if is_abandoned(data, current_ts) else 1
            if len(now_courses) > 1:
                _type = 0; c['name'] = " / ".join([x['name'] for x in now_courses])
            results.append({'user_id': uid, 'nickname': nickname, 'type': _type, 'mainDesc': c['name'], 'subDesc': f"{c['startTime']}-{c['endTime']} (余{remain}分)", 'order': remain})
        elif future_course:
            remain_min = int((datetime.strptime(future_course['startTime'], '%H:%M') - datetime.strptime(time_str, '%H:%M')).total_seconds() / 60)
            remain_text = f"{remain_min // 60}h" if remain_min > 60 else f"{remain_min}m"
            results.append({'user_id': uid, 'nickname': nickname, 'type': 3, 'mainDesc': future_course['name'], 'subDesc': f"{future_course['startTime']}-{future_course['endTime']} ({remain_text}后)", 'order': remain_min})
        else:
            results.append({'user_id': uid, 'nickname': nickname, 'type': 4, 'mainDesc': '今日课程已结束', 'subDesc': '辛苦啦~', 'order': 888})

    if not results: return None
    results.sort(key=lambda x: (x['type'], x['order']))
    tasks = [fetch_avatar(res['user_id']) for res in results]
    avatars = await asyncio.gather(*tasks)
    
    card_height, img_width = 110, 800
    img_height = 250 + len(results) * card_height
    img = Image.new("RGBA", (img_width, img_height), "#FFFFFF")
    overlay = Image.new("RGBA", (img_width, img_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img); draw_ov = ImageDraw.Draw(overlay)
    
    f_title, f_name, f_status, f_main, f_sub = get_plugin_font(46), get_plugin_font(32), get_plugin_font(20), get_plugin_font(22), get_plugin_font(16)
    colors = ['#3949AB', '#B13333', '#DB6F2D', '#3949AB', '#379151', '#7F7F7F']
    theme_green = '#00897B'
    
    draw.rectangle([20, 20, 100, 45], fill=theme_green); draw.rectangle([20, 20, 45, 100], fill=theme_green)
    draw.rectangle([img_width-100, img_height-45, img_width-20, img_height-20], fill=theme_green); draw.rectangle([img_width-45, img_height-100, img_width-20, img_height-20], fill=theme_green)
    
    title_text = "“群友在上什么课?”"
    title_w = draw.textbbox((0, 0), title_text, font=f_title)[2]
    draw.text(((img_width - title_w) // 2, 60), title_text, fill='black', font=f_title)
    draw_ov.rectangle([((img_width - title_w) // 2) - 10, 110, ((img_width + title_w) // 2) + 10, 125], fill=(0, 137, 123, 100))
    
    current_y = 170
    for i, res in enumerate(results):
        color_hex = colors[res['type']]
        r, g, b = int(color_hex[1:3], 16), int(color_hex[3:5], 16), int(color_hex[5:7], 16)
        img.paste(avatars[i], (80, current_y + 5), avatars[i])
        arr_y = current_y + 25
        draw_ov.polygon([(175, arr_y), (195, arr_y + 20), (175, arr_y + 40)], fill=(r, g, b, 80))
        draw_ov.polygon([(200, arr_y), (220, arr_y + 20), (200, arr_y + 40)], fill=(r, g, b, 140))
        draw.text((240, current_y), res['nickname'][:12], fill='#333333', font=f_name)
        status_w = draw.textbbox((0, 0), status_map[res['type']], font=f_status)[2]
        box_x, box_y, box_w, box_h = 240, current_y + 45, status_w + 16, 28
        draw.rectangle([box_x, box_y, box_x + box_w, box_y + box_h], fill=color_hex)
        draw.text((box_x + box_w/2, box_y + box_h/2), status_map[res['type']], fill='white', font=f_status, anchor='mm')
        draw.text((box_x + box_w + 12, box_y + 2), res['mainDesc'][:20], fill='#444444', font=f_main)
        draw.text((box_x + box_w + 12, box_y + 30), res['subDesc'], fill='#888888', font=f_sub)
        current_y += card_height
        
    final_img = Image.alpha_composite(img, overlay).convert("RGB")
    draw_f = ImageDraw.Draw(final_img)
    sign_text = f"GsSchedule - {now_dt.strftime('%Y/%m/%d %H:%M:%S')}"
    draw_f.text(((img_width - draw_f.textbbox((0,0), sign_text, font=f_sub)[2])//2, current_y + 20), sign_text, fill='gray', font=f_sub)
    buf = io.BytesIO(); final_img.save(buf, format='PNG', quality=95)
    return buf.getvalue()

async def draw_rank_list(results: list, title_text: str) -> bytes:
    """绘制群友上课时长排行榜"""
    if not results: return None
    tasks = [fetch_avatar(res['uid']) for res in results]
    avatars = await asyncio.gather(*tasks)
    card_height, img_width = 100, 800
    img_height = 250 + len(results) * card_height
    img = Image.new("RGBA", (img_width, img_height), "#FFFFFF")
    overlay = Image.new("RGBA", (img_width, img_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img); draw_ov = ImageDraw.Draw(overlay)
    f_title, f_rank, f_name, f_time, f_sub = get_plugin_font(44), get_plugin_font(36), get_plugin_font(30), get_plugin_font(28), get_plugin_font(16)
    theme_green, rank_colors = '#00897B', ['#FFD700', '#C0C0C0', '#CD7F32'] 
    draw.rectangle([20, 20, 100, 45], fill=theme_green); draw.rectangle([20, 20, 45, 100], fill=theme_green)
    draw.rectangle([img_width-100, img_height-45, img_width-20, img_height-20], fill=theme_green); draw.rectangle([img_width-45, img_height-100, img_width-20, img_height-20], fill=theme_green)
    title_w = draw.textbbox((0, 0), title_text, font=f_title)[2]
    draw.text(((img_width - title_w) // 2, 60), title_text, fill='black', font=f_title)
    draw_ov.rectangle([(img_width - title_w) // 2 - 10, 110, (img_width + title_w) // 2 + 10, 125], fill=(0, 137, 123, 100))
    current_y = 170
    for i, res in enumerate(results):
        medal_color = rank_colors[i] if i < 3 else '#EEEEEE'
        text_color = 'white' if i < 3 else '#666666'
        medal_x, medal_y = 80, current_y + 20
        draw.ellipse([medal_x, medal_y, medal_x + 60, medal_y + 60], fill=medal_color)
        draw.text((medal_x + 30, medal_y + 30), str(i+1), fill=text_color, font=f_rank, anchor='mm')
        img.paste(avatars[i], (160, current_y + 10), avatars[i])
        draw.text((270, current_y + 15), res['nickname'][:15], fill='#333333', font=f_name)
        time_str = f"{round(res['total'] / 3600, 1)} 小时"
        time_w = draw.textbbox((0, 0), time_str, font=f_time)[2]
        draw.text((img_width - 80 - time_w, current_y + 30), time_str, fill=theme_green, font=f_time)
        if i < len(results) - 1: draw.line([270, current_y + 90, img_width - 80, current_y + 90], fill='#F0F0F0', width=2)
        current_y += card_height
    final_img = Image.alpha_composite(img, overlay).convert("RGB")
    draw_f = ImageDraw.Draw(final_img)
    sign_text = f"GsSchedule Rank - {datetime.now().strftime('%Y/%m/%d %H:%M:%S')}"
    draw_f.text(((img_width - draw_f.textbbox((0,0), sign_text, font=f_sub)[2])//2, current_y + 20), sign_text, fill='gray', font=f_sub)
    buf = io.BytesIO(); final_img.save(buf, format='PNG', quality=95)
    return buf.getvalue()

async def draw_help_card() -> bytes:
    """彻底仿照参考图风格绘制图片版帮助"""
    HELP_DATA = [
        {"category": "🔍 基础查询", "cmds": [
            {"name": "sc查 [日期]", "desc": "查询个人或群友课表(支持艾特)", "eg": "示例: sc查 明天 / sc查 20260317"},
            {"name": "sc群友课表", "desc": "[群内] 查看当前群友上课状态长图", "eg": "示例: sc群友课表"},
            {"name": "sc排行 [0/1/2]", "desc": "[群内] 查看排行(0周/1学期/2日)", "eg": "示例: sc排行 / sc排行 2"}
        ]},
        {"category": "📥 课表导入", "cmds": [
            {"name": "sc set", "desc": "查看详细的课表导入说明", "eg": "示例: sc set"},
            {"name": "sc导入wakeup [口令]", "desc": "导入 WakeUp 分享口令的课表", "eg": "示例: sc导入wakeup ABCDEF"},
            {"name": "sc导入ics [链接]", "desc": "导入 ICS 日历文件的网络链接", "eg": "示例: sc导入ics http://..."},
            {"name": "发送分享文本", "desc": "直接发送App分享文本Bot自动识别", "eg": "示例: (直接发送WakeUp分享文本)"}
        ]},
        {"category": "🔓 群组共享", "cmds": [
            {"name": "sc共享课表", "desc": "允许本群显示你的课表状态和排行榜", "eg": "示例: sc共享课表"},
            {"name": "sc隐藏课表", "desc": "取消本群查看你的课表相关权限", "eg": "示例: sc隐藏课表"}
        ]},
        {"category": "⚙️ 个人设置", "cmds": [
            {"name": "sc提醒 [分钟]", "desc": "开启课前私信提醒(0为关闭)", "eg": "示例: sc提醒 15 / sc提醒 0"},
            {"name": "sc备注 [课程] [内容]", "desc": "给指定课程添加私人备注", "eg": "示例: sc备注 离散 记得带卷子"},
            {"name": "sc翘课", "desc": "切换今日翘课状态", "eg": "示例: sc翘课"},
            {"name": "sc删除", "desc": "清空你自己的全部课表数据", "eg": "示例: sc删除"}
        ]}
    ]
    img_width = 800
    f_title, f_cat, f_cmd, f_desc, f_eg, f_sub = get_plugin_font(54), get_plugin_font(30), get_plugin_font(26), get_plugin_font(20), get_plugin_font(18), get_plugin_font(18)
    theme_green, bg_color, card_color = '#00897B', '#F5F7FA', '#FFFFFF'
    text_main, text_sub, shadow_color = '#333333', '#888888', (0, 0, 0, 15)
    
    cmd_count, cat_count = sum([len(cat['cmds']) for cat in HELP_DATA]), len(HELP_DATA)
    img_height = 370 + cat_count * 50 + cmd_count * 100 
    
    img = Image.new("RGBA", (img_width, img_height), bg_color)
    overlay = Image.new("RGBA", (img_width, img_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img); draw_ov = ImageDraw.Draw(overlay)
    
    draw.ellipse([50, 70, 120, 140], fill=theme_green)
    draw.text((85, 105), "📚", fill='white', font=get_plugin_font(36), anchor='mm')
    draw.text((140, 75), "GsSchedule 帮助菜单", fill=text_main, font=f_title)
    draw.line([50, 160, img_width - 50, 160], fill='#E0E0E0', width=2)
    
    current_y = 190
    for cat in HELP_DATA:
        draw.rectangle([50, current_y, 62, current_y + 28], fill=theme_green)
        draw.text((75, current_y - 2), cat['category'], fill=text_main, font=f_cat)
        current_y += 50
        for cmd in cat['cmds']:
            # 核心修正：此处传入 img (Image对象) 而非 draw (ImageDraw对象)
            draw_rounded_rect_with_shadow(draw, img, (50, current_y, 700, 85), 12, card_color, shadow_color, shadow_blur=10, shadow_offset=(0, 4))
            draw.text((80, current_y + 15), cmd['name'], fill=theme_green, font=f_cmd)
            draw.text((80, current_y + 48), cmd['desc'], fill=text_main, font=f_desc)
            eg_w = draw.textbbox((0, 0), cmd['eg'], font=f_eg)[2]
            draw.text((720 - eg_w, current_y + 50), cmd['eg'], fill=text_sub, font=f_eg)
            current_y += 100
            
    final_img = img.convert("RGB")
    draw_f = ImageDraw.Draw(final_img)
    sign = f"GsSchedule - {datetime.now().strftime('%Y/%m/%d')}"
    sw = draw_f.textbbox((0,0), sign, font=f_sub)[2]
    draw_f.text(((img_width - sw)//2, img_height - 60), sign, fill='gray', font=f_sub)
    buf = io.BytesIO(); final_img.save(buf, format='PNG', quality=95)
    return buf.getvalue()