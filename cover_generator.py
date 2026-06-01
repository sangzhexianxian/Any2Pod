# -*- coding: utf-8 -*-
"""
Any2Pod - 封面生成器
基于豆包 Seedream 5.0 文生图 API 生成背景图，叠加排版文字。
输出 1080×1920 竖版封面，可直接用于剪映。
"""

import os
import re
import sys
import json
import time
import requests
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
from dotenv import load_dotenv

load_dotenv()

# ========================================
# 火山方舟 · 豆包文生图 API（从环境变量读取）
# ========================================
ARK_API_KEY = os.environ.get("ARK_API_KEY", "")
ARK_ENDPOINT = "https://ark.cn-beijing.volces.com/api/v3/images/generations"
IMAGE_MODEL = "doubao-seedream-5-0-260128"

# ========================================
# 画布尺寸
# ========================================
WIDTH = 1080
HEIGHT = 1920

# ========================================
# 统一风格模板
# ========================================
STYLE_BASE = (
    "A cinematic podcast cover background, 9:16 vertical format. "
    "Clean minimalist composition with abstract flowing gradients. "
    "Soft volumetric lighting from one side, creating depth and dimension. "
    "Dark atmospheric background with elegant color accents. "
    "Floating translucent geometric shapes suggestive of sound waves or audio frequencies. "
    "Professional studio aesthetic, ultra high quality, 8K, sharp focus. "
    "NO text, NO letters, NO words, NO numbers anywhere in the image."
)

TOPIC_STYLE_MAP = {
    "运动": "dynamic energy lines, warm amber and golden particles, sense of motion",
    "超慢跑": "flowing running silhouettes, soft golden hour light, peaceful motion trails",
    "健康": "organic botanical abstract shapes, calming mint and teal tones, fresh dewdrop bokeh",
    "养生": "serene zen garden patterns, warm jade green, gentle morning light rays",
    "科技": "geometric wireframe meshes, neon cyan and electric blue, holographic floating nodes",
    "财经": "elegant abstract curves, deep navy with champagne gold accents, flowing data strands",
    "心理": "soft ethereal waves, lavender and rose gold gradients, dreamy atmospheric glow",
    "教育": "structured geometric grids, warm amber lights, knowledge tree abstract motifs",
    "饮食": "warm terracotta orange, soft kitchen herb green, swirling steam and spices",
    "旅行": "aerial landscape contours, sunset coral to deep purple, wanderlust trails",
    "音乐": "floating soundwave rings, deep indigo to magenta, resonant frequency patterns",
}

DEFAULT_STYLE = "elegant flowing gradients, deep midnight blue to violet transitions, scattered light particles, cinematic mood"


def _detect_topic_style(topic: str) -> str:
    """根据主题关键词匹配视觉风格描述"""
    combined = (topic or "") + " " + (topic or "")
    for keyword, style_desc in TOPIC_STYLE_MAP.items():
        if keyword in combined:
            return style_desc
    return DEFAULT_STYLE


def _build_prompt(title: str, topic: str) -> str:
    """构建文生图 prompt"""
    topic_style = _detect_topic_style(topic + title)
    prompt = f"{STYLE_BASE} Visual elements: {topic_style}."
    return prompt


def _call_seedream_api(prompt: str, timeout: int = 120) -> str:
    """调用豆包 Seedream 5.0 文生图 API"""
    if not ARK_API_KEY:
        raise RuntimeError("ARK_API_KEY 未配置，请在 .env 中设置")

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {ARK_API_KEY}",
    }
    payload = {
        "model": IMAGE_MODEL,
        "prompt": prompt,
        "size": "2K",
        "sequential_image_generation": "disabled",
        "stream": False,
        "response_format": "url",
        "watermark": False,
    }

    resp = requests.post(ARK_ENDPOINT, headers=headers, json=payload, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()

    if "data" in data and len(data["data"]) > 0:
        url = data["data"][0].get("url", "")
        if url:
            return url

    err_msg = data.get("error", {}).get("message", json.dumps(data, ensure_ascii=False))
    raise RuntimeError(f"Seedream API 返回异常: {err_msg}")


def _download_image(url: str, timeout: int = 60) -> Image.Image:
    """下载图片 URL 并转为 RGBA PIL Image"""
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    img = Image.open(BytesIO(resp.content))
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    return img


# ========================================
# 字体加载
# ========================================
def _load_font(size: int, weight: str = "regular") -> ImageFont.FreeTypeFont:
    """加载字体，支持 regular / bold / light"""
    candidates = []

    if weight == "light":
        candidates = [
            "C:/Windows/Fonts/msyhl.ttc",
            "C:/Windows/Fonts/Dengl.ttf",
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/simhei.ttf",
            # Linux / macOS fallback
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Light.ttc",
            "/System/Library/Fonts/PingFang.ttc",
        ]
    elif weight == "bold":
        candidates = [
            "C:/Windows/Fonts/msyhbd.ttc",
            "C:/Windows/Fonts/Dengb.ttf",
            "C:/Windows/Fonts/simhei.ttf",
            "C:/Windows/Fonts/msyh.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
            "/System/Library/Fonts/PingFang.ttc",
        ]
    else:
        candidates = [
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/Deng.ttf",
            "C:/Windows/Fonts/simhei.ttf",
            "C:/Windows/Fonts/simsun.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/System/Library/Fonts/PingFang.ttc",
        ]

    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


# ========================================
# 文字工具
# ========================================
def _wrap_lines(draw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list:
    """中文自动换行"""
    if not text:
        return []
    lines = []
    line = ""
    for ch in text:
        test = line + ch
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] > max_w and line:
            lines.append(line)
            line = ch
        else:
            line = test
    if line:
        lines.append(line)
    return lines


def _text_with_shadow(draw, xy, text, font, fill, shadow_xy=(5, 5), shadow_fill=(0, 0, 0, 120)):
    """带阴影的文字绘制"""
    draw.text((xy[0] + shadow_xy[0], xy[1] + shadow_xy[1]),
              text, font=font, fill=shadow_fill)
    draw.text(xy, text, font=font, fill=fill)


def _render_overlay(bg_img: Image.Image, title: str, subtitle: str = "",
                    brand_name: str = "Any2Pod") -> Image.Image:
    """玻璃卡片布局：背景图全貌可见，标题置于半透明毛玻璃卡片中"""
    bg_img = bg_img.resize((WIDTH, HEIGHT), Image.LANCZOS)

    brand_font = _load_font(34, weight="light")
    title_font = _load_font(110, weight="bold")

    margin = 100
    card_pad_x = 70
    card_pad_y = 60
    max_text_w = WIDTH - margin * 2 - card_pad_x * 2

    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(overlay)

    title_lines = _wrap_lines(overlay_draw, title, title_font, max_text_w)
    if len(title_lines) > 3:
        title_lines = title_lines[:3]
        if len(title_lines[2]) > 10:
            title_lines[2] = title_lines[2][:9] + "…"

    line_h = 140
    line_widths = []
    for line in title_lines:
        bb = overlay_draw.textbbox((0, 0), line, font=title_font)
        line_widths.append(bb[2] - bb[0])

    first_bbox = overlay_draw.textbbox((0, 0), title_lines[0], font=title_font)
    text_h = first_bbox[3] - first_bbox[1]
    total_title_h = text_h * len(title_lines) + (line_h - text_h) * (len(title_lines) - 1)

    max_line_w = max(line_widths) if line_widths else 0

    card_w = max_line_w + card_pad_x * 2
    card_h = total_title_h + card_pad_y * 2

    card_x = (WIDTH - card_w) // 2
    card_top_area = int(HEIGHT * 0.42)
    card_bottom_area = HEIGHT - 160
    card_y = (card_top_area + card_bottom_area - card_h) // 2

    overlay_draw.rounded_rectangle(
        [card_x, card_y, card_x + card_w, card_y + card_h],
        radius=20,
        fill=(10, 10, 20, 165),
    )
    overlay_draw.rounded_rectangle(
        [card_x, card_y, card_x + card_w, card_y + card_h],
        radius=20,
        outline=(255, 255, 255, 35),
        width=1,
    )

    bg_img = Image.alpha_composite(bg_img, overlay)
    draw = ImageDraw.Draw(bg_img, "RGBA")

    # 品牌名
    brand_y = 86
    bb = draw.textbbox((0, 0), brand_name, font=brand_font)
    brand_w = bb[2] - bb[0]
    brand_x = (WIDTH - brand_w) // 2
    draw.text((brand_x, brand_y), brand_name, font=brand_font,
              fill=(255, 255, 255, 150))

    line_y = brand_y + bb[3] + 16
    line_len = 200
    draw.line(
        [(WIDTH - line_len) // 2, line_y,
         (WIDTH + line_len) // 2, line_y],
        fill=(255, 255, 255, 40), width=1,
    )

    # 主标题
    for i, line in enumerate(title_lines):
        line_w = line_widths[i]
        line_x = (WIDTH - line_w) // 2
        line_y = card_y + card_pad_y + i * line_h
        _text_with_shadow(draw, (line_x, line_y), line, title_font,
                          fill=(255, 255, 255, 248),
                          shadow_xy=(4, 4), shadow_fill=(0, 0, 0, 80))

    return bg_img


# ========================================
# 对外接口
# ========================================
def generate_cover(title: str, subtitle: str = "",
                   topic: str = "", brand_name: str = "Any2Pod",
                   output_path: str = "cover.jpg") -> str:
    """
    生成播客封面图（完整流程）

    Args:
        title:     主标题（10-20字）
        subtitle:  副标题
        topic:     播客主题（用于风格匹配）
        brand_name: 品牌名
        output_path: 输出文件路径
    Returns:
        输出文件路径
    """
    print(f"[Cover] 主题: {topic[:30] if topic else '(无)'}")
    print(f"[Cover] 标题: {title[:40]}")

    prompt = _build_prompt(title, topic)
    print(f"[Cover] Prompt: {prompt[:120]}...")

    bg_img = None
    try:
        image_url = _call_seedream_api(prompt, timeout=120)
        print(f"[Cover] AI 生成成功, 正在下载...")
        bg_img = _download_image(image_url, timeout=60)
        print(f"[Cover] 背景图下载完成 ({bg_img.size[0]}×{bg_img.size[1]})")
    except Exception as e:
        print(f"[Cover] AI 生图失败: {e}")
        print("[Cover] 回退：使用纯色渐变背景")
        bg_img = Image.new("RGBA", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(bg_img, "RGBA")
        for y in range(HEIGHT):
            ratio = y / HEIGHT
            r = int(15 + 40 * ratio)
            g = int(20 + 20 * ratio)
            b = int(40 + 50 * ratio)
            draw.line([(0, y), (WIDTH, y)], fill=(r, g, b, 255))

    result_img = _render_overlay(bg_img, title, subtitle, brand_name=brand_name)

    rgb = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    if result_img.mode == "RGBA":
        rgb.paste(result_img, mask=result_img.split()[3])
    else:
        rgb = result_img.convert("RGB")

    rgb.save(output_path, "JPEG", quality=92)
    print(f"[Cover] 已保存: {output_path}")
    return output_path


def generate_cover_from_metadata(metadata: dict, topic: str = "",
                                 brand_name: str = "Any2Pod",
                                 output_dir: str = "output") -> str:
    """
    main.py 调用入口：从元数据生成封面
    """
    title = metadata.get("title", topic or "播客节目")
    short_title = metadata.get("short_title", "")

    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "cover.jpg")

    try:
        return generate_cover(
            title=title,
            subtitle=short_title,
            topic=topic,
            brand_name=brand_name,
            output_path=output_path,
        )
    except Exception as e:
        print(f"[Cover] 生成失败: {e}")
        import traceback
        traceback.print_exc()
        return None


if __name__ == "__main__":
    test_meta = {
        "title": "超慢跑凭什么火？懒人也能轻松瘦！",
        "short_title": "科学超慢跑",
    }
    path = generate_cover_from_metadata(
        test_meta,
        topic="科学超慢跑的好处",
        brand_name="Any2Pod",
        output_dir="output",
    )
    if path:
        print(f"\n[OK] 测试封面: {path}")
