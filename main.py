# -*- coding: utf-8 -*-
"""
Any2Pod — 万物皆可播客
======================
工作流：
  1. 支持三种输入模式：主题 / 文案 / 文章URL
  2. 可选邮件监听模式（轮询 QQ邮箱收件箱）
  3. 生成 AI 双人播客音频 + SRT 字幕 + 文案
  4. 通过 DeepSeek 生成发布元数据（标题/描述/标签）
  5. 通过豆包 Seedream 生成 AI 封面图
  6. 将全部资产打包发送回邮箱（或直接保存到本地）

用法：
  python main.py                        # 单次邮件轮询
  python main.py --daemon               # 持续监听（每60秒一轮）
  python main.py --topic "话题"          # 直接指定主题
  python main.py --url "https://..."     # 抓取文章生成播客
  python main.py --list                 # 列出最近邮件（诊断）
  python main.py --debug                # 详细调试模式
"""

import argparse
import asyncio
import email
import imaplib
import json
import os
import re
import smtplib
import sys
import socket
import time
import traceback
from datetime import datetime
from email.header import decode_header
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email import encoders

import requests
from dotenv import load_dotenv

load_dotenv()

# BeautifulSoup 用于解析 URL 网页内容
try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False

from podcast_engine import generate_podcast, segments_to_script
from cover_generator import generate_cover_from_metadata

# 修复 Windows 控制台 GBK 编码问题
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# ================================================================
# 配置（从环境变量读取）
# ================================================================

EMAIL_ADDRESS = os.environ.get("EMAIL_ADDRESS", "")
EMAIL_AUTH_CODE = os.environ.get("EMAIL_AUTH_CODE", "")

IMAP_SERVER = "imap.qq.com"
IMAP_PORT = 993
SMTP_SERVER = "smtp.qq.com"
SMTP_PORT = 465

DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")

# 触发邮件识别
TRIGGER_PREFIXES = ["[播客]", "【播客】", "[podcast]", "[PODCAST]"]
ALLOWED_SENDERS = os.environ.get("ALLOWED_SENDERS", "").split(",")
ALLOWED_SENDERS = [s.strip() for s in ALLOWED_SENDERS if s.strip()]

OUTPUT_DIR = os.environ.get("OUTPUT_DIR", "output")
PROCESSED_UID_FILE = "processed_uids.txt"
POLL_INTERVAL = int(os.environ.get("POLL_INTERVAL", "60"))
EMAIL_ENABLED = bool(EMAIL_ADDRESS and EMAIL_AUTH_CODE)

# ================================================================
# 日志
# ================================================================

def log(msg: str):
    """同时输出到控制台和日志文件"""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    try:
        with open("podcast.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass

# ================================================================
# 工具函数
# ================================================================

def decode_mime_words(header_value):
    """解码 MIME 编码的邮件头"""
    if not header_value:
        return ""
    parts = decode_header(header_value)
    result = []
    for text, charset in parts:
        if isinstance(text, bytes):
            result.append(text.decode(charset or "utf-8", errors="replace"))
        else:
            result.append(text)
    return "".join(result)


def get_email_body(msg):
    """提取邮件正文（优先纯文本，其次HTML）"""
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            disposition = str(part.get("Content-Disposition", ""))
            if "attachment" in disposition:
                continue
            if content_type == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace").strip()
        for part in msg.walk():
            content_type = part.get_content_type()
            if content_type == "text/html":
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    html = payload.decode(charset, errors="replace")
                    plain = re.sub(r"<[^>]+>", " ", html)
                    plain = re.sub(r"\s+", " ", plain).strip()
                    return plain
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            return payload.decode(charset, errors="replace").strip()
    return ""


def load_processed_uids():
    if os.path.exists(PROCESSED_UID_FILE):
        with open(PROCESSED_UID_FILE, "r") as f:
            return set(line.strip() for line in f if line.strip())
    return set()


def save_processed_uid(uid):
    uids = load_processed_uids()
    uids.add(uid)
    recent = list(uids)[-1000:]
    with open(PROCESSED_UID_FILE, "w") as f:
        for u in recent:
            f.write(f"{u}\n")


def extract_email_address(from_field: str) -> str:
    """从 From 字段中提取纯邮箱地址"""
    match = re.search(r'[\w.+-]+@[\w-]+\.[\w.-]+', from_field)
    return match.group(0).lower() if match else from_field.lower()

# ================================================================
# DeepSeek：生成发布元数据
# ================================================================

def call_deepseek(messages, temperature=0.7, max_tokens=4096, timeout=120):
    if not DEEPSEEK_API_KEY:
        raise RuntimeError("DEEPSEEK_API_KEY 未配置，请在 .env 中设置")

    resp = requests.post(
        f"{DEEPSEEK_BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": DEEPSEEK_MODEL,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def generate_publish_metadata(topic: str, script: str):
    prompt = f"""你是一位顶级短视频运营专家。请根据以下播客内容，生成一份用于发布短视频的元数据。

**播客主题**: {topic}

**完整对话文案**:
{script}

请生成以下内容，并以 JSON 格式返回（不要包含其他文字）：

```json
{{
  "title": "视频标题（10-20字，吸引眼球，可带数字、悬念、情绪）",
  "short_title": "短标题（5-10字，适合做封面文字）",
  "description": "视频描述文案（2-5句话概括内容亮点，结尾附5-8个以#开头的相关标签）"
}}
```

要求：
1. 标题要有吸引力，适合抖音/视频号/小红书等平台
2. 短标题精简有力，一眼能看清主题
3. 描述要提炼内容价值，标签精准匹配话题
4. 只返回 JSON，不要其他解释文字
"""
    try:
        result = call_deepseek([
            {"role": "system", "content": "你是顶级短视频运营专家，擅长撰写爆款标题和视频描述。只返回精确的 JSON。"},
            {"role": "user", "content": prompt},
        ], temperature=0.8, max_tokens=2048)

        json_match = re.search(r"\{[\s\S]*\}", result)
        if json_match:
            return json.loads(json_match.group(0))
        log(f"[元数据] JSON 解析失败，原始返回: {result[:200]}")
        return None
    except Exception as e:
        log(f"[元数据] 生成失败: {e}")
        return None

# ================================================================
# 邮件发送
# ================================================================

def send_result_email(topic: str, files: dict, metadata: dict, segments: list):
    if not EMAIL_ENABLED:
        log("[邮件] 邮箱未配置，跳过发送")
        return False

    log(f"[邮件] 正在发送到 {EMAIL_ADDRESS}...")

    msg = MIMEMultipart()
    msg["From"] = EMAIL_ADDRESS
    msg["To"] = EMAIL_ADDRESS
    msg["Subject"] = f"【Any2Pod 生成完毕】{topic}"

    duration = segments[-1]["end"] if segments else 0
    mins = int(duration // 60)
    secs = int(duration % 60)
    seg_count = len(segments)

    meta_title = metadata.get("title", topic) if metadata else topic
    meta_short = metadata.get("short_title", topic[:8]) if metadata else topic[:8]
    meta_desc = metadata.get("description", "") if metadata else ""

    body_html = f"""<div style="max-width:600px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;padding:20px;">
<h2 style="color:#1a1a2e;border-bottom:2px solid #6c63ff;padding-bottom:10px;">Any2Pod - 播客生成完毕</h2>

<table style="width:100%;border-collapse:collapse;margin:16px 0;">
<tr><td style="padding:6px 12px;color:#666;width:80px;">主题</td><td style="padding:6px 12px;"><strong>{topic}</strong></td></tr>
<tr><td style="padding:6px 12px;color:#666;">时长</td><td style="padding:6px 12px;">{mins}分{secs}秒</td></tr>
<tr><td style="padding:6px 12px;color:#666;">对话段数</td><td style="padding:6px 12px;">{seg_count} 段</td></tr>
<tr><td style="padding:6px 12px;color:#666;">生成时间</td><td style="padding:6px 12px;">{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</td></tr>
</table>

<div style="background:#f0f0ff;border-radius:8px;padding:16px;margin:16px 0;">
<h3 style="margin:0 0 8px;color:#6c63ff;">[视频发布信息] 一键复制</h3>

<div style="background:#fff;border-radius:6px;padding:12px;margin:8px 0;">
<p style="margin:0 0 4px;color:#888;font-size:12px;">标题</p>
<p style="margin:0;font-size:16px;font-weight:bold;color:#1a1a2e;">{meta_title}</p>
</div>

<div style="background:#fff;border-radius:6px;padding:12px;margin:8px 0;">
<p style="margin:0 0 4px;color:#888;font-size:12px;">短标题</p>
<p style="margin:0;font-size:14px;font-weight:bold;color:#6c63ff;">{meta_short}</p>
</div>

<div style="background:#fff;border-radius:6px;padding:12px;margin:8px 0;">
<p style="margin:0 0 4px;color:#888;font-size:12px;">视频描述（含标签）</p>
<p style="margin:0;font-size:14px;line-height:1.7;color:#333;white-space:pre-wrap;">{meta_desc}</p>
</div>
</div>

<div style="background:#f5f5f5;border-radius:8px;padding:12px;margin:16px 0;">
<p style="margin:0;font-size:13px;color:#666;">[附件清单]</p>
<ul style="margin:8px 0 0;padding-left:20px;">
<li>播客封面图 (.jpg) — 9:16 竖版，可直接用于剪映封面</li>
<li>播客音频文件 (.mp3)</li>
<li>完整字幕文件 (.srt)</li>
<li>逐字字幕文件 (.srt)</li>
<li>播客文案 (.txt)</li>
<li>发布元数据 (.json)</li>
</ul>
</div>

<p style="color:#999;font-size:12px;margin-top:24px;">由 <a href="https://github.com/sangzhexianxian/Any2Pod" style="color:#6c63ff;">Any2Pod</a> 自动生成</p>
</div>"""

    msg.attach(MIMEText(body_html, "html", "utf-8"))

    for filename, filepath in files.items():
        if filepath and os.path.exists(filepath):
            with open(filepath, "rb") as f:
                attachment = MIMEBase("application", "octet-stream")
                attachment.set_payload(f.read())
                encoders.encode_base64(attachment)
                attachment.add_header("Content-Disposition", "attachment", filename=filename)
                msg.attach(attachment)

    max_retries = 3
    for attempt in range(1, max_retries + 1):
        try:
            with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, timeout=30) as server:
                server.login(EMAIL_ADDRESS, EMAIL_AUTH_CODE)
                server.sendmail(EMAIL_ADDRESS, EMAIL_ADDRESS, msg.as_string())
            log(f"[邮件] 发送成功 -> {EMAIL_ADDRESS}")
            return True
        except Exception as e:
            if attempt < max_retries:
                wait = attempt * 3
                log(f"[邮件] 发送失败 (尝试 {attempt}/{max_retries}): {e}，{wait}秒后重试...")
                time.sleep(wait)
            else:
                log(f"[邮件] 发送失败 (已重试 {max_retries} 次): {e}")
                return False

# ================================================================
# 输入解析：主题 / 文案 / URL
# ================================================================

def is_url(text: str) -> bool:
    return text.startswith("http://") or text.startswith("https://")


def fetch_url_content(url: str) -> str:
    """抓取 URL 网页内容，支持微信公众号等平台"""
    log(f"[URL] 正在抓取: {url}")

    resp = requests.get(
        url,
        timeout=30,
        headers={
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                           "AppleWebKit/537.36 (KHTML, like Gecko) "
                           "Chrome/120.0.0.0 Safari/537.36"),
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "zh-CN,zh;q=0.9",
        },
    )
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"

    html = resp.text
    log(f"[URL] 响应状态: {resp.status_code}, 页面大小: {len(html)} 字符")

    title = ""
    body = ""

    if HAS_BS4:
        soup = BeautifulSoup(html, "html.parser")

        og_title = soup.find("meta", property="og:title") or soup.find("meta", attrs={"name": "og:title"})
        if og_title and og_title.get("content"):
            title = og_title["content"].strip()

        if not title:
            js_match = re.search(r'var\s+msg_title\s*=\s*["\'](.+?)["\']', html)
            if js_match:
                title = js_match.group(1).strip()

        if not title:
            for tag in soup.find_all("h1"):
                cls = " ".join(tag.get("class", []))
                if "rich_media_title" in cls:
                    title = tag.get_text(strip=True)
                    break

        if not title and soup.title:
            raw_title = soup.title.get_text(strip=True)
            if raw_title and raw_title not in ("微信公众平台", ""):
                title = raw_title

        log(f"[URL] 标题: {title if title else '(未提取到)'}")

        for tag in soup.find_all(["script", "style", "nav", "footer", "header",
                                   "iframe", "noscript", "form", "button",
                                   "mp-common-profile", "mp-common-comment", "mp-common-bottomad"]):
            tag.decompose()

        content_container = None

        if "mp.weixin.qq.com" in url:
            content_container = (
                soup.find("div", id="js_content") or
                soup.find("div", class_="rich_media_content") or
                soup.find("div", class_=re.compile(r"rich_media_area_primary", re.I))
            )
            if content_container:
                log("[URL] 命中：微信文章容器")

        if not content_container:
            content_container = soup.find("article") or soup.find("main")

        if not content_container:
            content_container = (
                soup.find(class_=re.compile(r"article|content|post|entry", re.I)) or
                soup.find(id=re.compile(r"article|content|post|entry", re.I))
            )

        if not content_container:
            content_container = soup.body

        if content_container:
            for br in content_container.find_all("br"):
                br.replace_with("\n")
            body = content_container.get_text(separator="\n", strip=True)
    else:
        title_match = re.search(r"<title>(.+?)</title>", html, re.I | re.S)
        if title_match:
            title = re.sub(r"<[^>]+>", "", title_match.group(1)).strip()

        wx_match = re.search(r'id="js_content"[^>]*>(.*?)</div>\s*</div>', html, re.S)
        if wx_match:
            body = re.sub(r"<[^>]+>", "\n", wx_match.group(1))
        else:
            plain = re.sub(r"<(script|style|nav|footer|header|iframe|noscript)[^>]*>.*?</\1>",
                           "", html, flags=re.I | re.S)
            plain = re.sub(r"<[^>]+>", " ", plain)
            plain = re.sub(r"&[a-z]+;", " ", plain)
            plain = re.sub(r"\s+", "\n", plain).strip()
            body = plain

    body = re.sub(r"\n{3,}", "\n\n", body)
    lines = [ln.strip() for ln in body.split("\n") if ln.strip()]
    body = "\n".join(lines)

    max_chars = 3000
    if len(body) > max_chars:
        body = body[:max_chars] + "\n...(内容已截断)"

    result = f"标题：{title}\n\n{body}" if title else body
    log(f"[URL] 提取完成: {len(result)} 字符 (标题: {title[:50] if title else '无'})")
    return result


def prepare_input(raw: str) -> tuple[str, str]:
    """处理原始输入，返回 (input_type, podcast_input)"""
    raw = raw.strip()

    if is_url(raw):
        try:
            content = fetch_url_content(raw)
            return "url", content
        except Exception as e:
            log(f"[URL] 抓取失败: {e}，将原始文本作为主题")
            return "topic", raw[:200]

    if len(raw) > 80:
        return "script", raw
    else:
        return "topic", raw


# ================================================================
# 核心工作流
# ================================================================

async def process_topic(raw_input: str):
    input_type, podcast_input = prepare_input(raw_input)
    type_labels = {"url": "URL 文章", "script": "文案", "topic": "主题"}

    if input_type == "url":
        display_topic = raw_input[:60] + ("..." if len(raw_input) > 60 else "")
    else:
        display_topic = raw_input[:80]

    log(f"{'='*60}")
    log(f"  Any2Pod - 开始处理 | 类型={type_labels.get(input_type, input_type)}")
    log(f"  输入: {display_topic}")
    log(f"{'='*60}")

    ts_dir = datetime.now().strftime("%Y%m%d_%H%M%S")
    work_dir = os.path.join(OUTPUT_DIR, ts_dir)
    os.makedirs(work_dir, exist_ok=True)

    if input_type == "url":
        src_path = os.path.join(work_dir, f"source_{ts_dir}.txt")
        with open(src_path, "w", encoding="utf-8") as f:
            f.write(f"原始URL: {raw_input}\n\n{podcast_input}")
        log(f"  [OK] 原文保存: {os.path.basename(src_path)}")

    # Step 1: 生成播客
    log("[Step 1/4] 生成播客音频...")
    try:
        audio_path, srt_full, srt_word, segments = await generate_podcast(podcast_input, work_dir)
    except Exception as e:
        log(f"[失败] 播客生成失败: {e}")
        traceback.print_exc()
        return

    duration = segments[-1]["end"] if segments else 0
    log(f"  [OK] 时长: {duration:.0f}秒, 对话: {len(segments)}段")

    # Step 2: 生成文案 + 元数据
    log("[Step 2/4] 生成文案和发布元数据...")
    script_text = segments_to_script(segments)
    script_path = os.path.join(work_dir, f"podcast_{ts_dir}_script.txt")
    with open(script_path, "w", encoding="utf-8") as f:
        f.write(f"输入类型：{type_labels.get(input_type, input_type)}\n")
        f.write(f"原始输入：{display_topic}\n")
        f.write(f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"总时长：{duration:.0f}秒\n")
        f.write(f"{'='*50}\n\n")
        f.write(script_text)

    metadata = generate_publish_metadata(display_topic, script_text)
    if metadata:
        meta_path = os.path.join(work_dir, f"podcast_{ts_dir}_metadata.json")
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
        log(f"  [OK] 标题: {metadata.get('title', 'N/A')}")
    else:
        meta_path = None
        metadata = {"title": display_topic, "short_title": display_topic[:8], "description": ""}
        log("  [WARN] 元数据生成失败，使用默认值")

    # Step 3: 生成封面图
    log("[Step 3/4] 生成封面图...")
    try:
        cover_path = generate_cover_from_metadata(metadata, topic=display_topic, output_dir=work_dir)
        if not cover_path or not os.path.exists(cover_path):
            cover_path = None
    except Exception as e:
        log(f"  [WARN] 封面生成异常: {e}")
        cover_path = None

    # Step 4: 发送邮件（可选）
    log("[Step 4/4] 发送结果...")
    files = {
        os.path.basename(audio_path): audio_path,
        os.path.basename(srt_full): srt_full,
        os.path.basename(srt_word): srt_word,
        os.path.basename(script_path): script_path,
    }
    if meta_path:
        files[os.path.basename(meta_path)] = meta_path
    if cover_path:
        files[os.path.basename(cover_path)] = cover_path

    if EMAIL_ENABLED:
        send_result_email(display_topic, files, metadata, segments)
    else:
        log(f"  [信息] 邮箱未配置，所有文件已保存至: {work_dir}")
        for name in files:
            log(f"    - {name}")

    log(f"{'='*60}")
    log(f"  [DONE] 处理完成!")
    log(f"{'='*60}")

# ================================================================
# IMAP 邮件轮询
# ================================================================

def check_for_trigger_emails(verbose=False):
    """连接 IMAP，查找未处理的触发邮件"""
    if not EMAIL_ENABLED:
        log("[IMAP] 邮箱未配置，跳过邮件检查")
        return []

    processed = load_processed_uids()
    trigger_emails = []

    try:
        log(f"[IMAP] 连接 {IMAP_SERVER}:{IMAP_PORT}...")
        socket.setdefaulttimeout(15)
        mail = imaplib.IMAP4_SSL(IMAP_SERVER, IMAP_PORT, timeout=15)
        mail.login(EMAIL_ADDRESS, EMAIL_AUTH_CODE)
        mail.select("INBOX")

        status, data = mail.search(None, "ALL")
        if status != "OK":
            mail.logout()
            return []

        all_uids = data[0].split()
        recent_uids = all_uids[-30:] if len(all_uids) > 30 else all_uids
        log(f"[IMAP] 扫描最近 {len(recent_uids)} 封邮件")

        for uid in recent_uids:
            uid_str = uid.decode()
            if uid_str in processed:
                continue

            status, msg_data = mail.fetch(uid, "(RFC822)")
            if status != "OK":
                continue

            raw_email = msg_data[0][1]
            msg = email.message_from_bytes(raw_email)

            raw_from = msg.get("From", "")
            from_field = decode_mime_words(raw_from)
            from_addr = extract_email_address(from_field)

            raw_subject = msg.get("Subject", "")
            subject = decode_mime_words(raw_subject)

            if verbose:
                log(f"[DEBUG] UID={uid_str} From={from_addr} Subject={subject[:60]}")

            if from_addr not in ALLOWED_SENDERS:
                continue

            is_trigger = False
            topic = ""
            subject_lower = subject.strip()
            for prefix in TRIGGER_PREFIXES:
                if subject_lower.lower().startswith(prefix.lower()):
                    topic = subject[len(prefix):].strip()
                    if not topic:
                        body = get_email_body(msg)
                        if body:
                            topic = body.split("\n")[0].strip()[:100]
                    is_trigger = True
                    log(f"[IMAP] >>> 触发邮件: {topic}")
                    break

            if is_trigger and topic:
                processed.add(uid_str)
                trigger_emails.append((uid_str, topic))
                save_processed_uid(uid_str)

        mail.logout()

    except imaplib.IMAP4.error as e:
        log(f"[IMAP] 认证失败: {e}")
        log("  请确认 QQ 邮箱已开启 IMAP，并使用授权码登录")
    except Exception as e:
        log(f"[IMAP] 检查出错: {e}")

    return trigger_emails


def list_recent_emails(count=20):
    """列出最近 N 封邮件（诊断用）"""
    if not EMAIL_ENABLED:
        print("邮箱未配置，无法列出邮件。请先配置 .env 文件。")
        return

    try:
        socket.setdefaulttimeout(15)
        mail = imaplib.IMAP4_SSL(IMAP_SERVER, IMAP_PORT, timeout=15)
        mail.login(EMAIL_ADDRESS, EMAIL_AUTH_CODE)
        mail.select("INBOX")

        status, data = mail.search(None, "ALL")
        if status != "OK":
            print("搜索失败")
            mail.logout()
            return

        all_uids = data[0].split()
        recent = all_uids[-count:] if len(all_uids) > count else all_uids
        print(f"\n收件箱共 {len(all_uids)} 封邮件, 展示最近 {len(recent)} 封:")
        print("=" * 70)

        for uid in reversed(recent):
            uid_str = uid.decode()
            status, msg_data = mail.fetch(uid, "(RFC822)")
            if status != "OK":
                continue
            msg = email.message_from_bytes(msg_data[0][1])

            from_field = decode_mime_words(msg.get("From", ""))
            from_addr = extract_email_address(from_field)
            subject = decode_mime_words(msg.get("Subject", ""))
            date = msg.get("Date", "")[:25]
            is_allowed = "TRIGGER" if from_addr in ALLOWED_SENDERS else "OTHER"

            print(f"\nUID={uid_str} [{is_allowed}] {date}")
            print(f"  From:    {from_addr}")
            print(f"  Subject: {repr(subject[:80])}")
            if is_allowed == "TRIGGER":
                for prefix in TRIGGER_PREFIXES:
                    match = subject.strip().lower().startswith(prefix.lower())
                    if match:
                        topic = subject[len(prefix):].strip()
                        print(f"  >>> 触发匹配! topic='{topic}'")

        mail.logout()
        print("\n" + "=" * 70)
        print("提示: 触发条件 = From 在 ALLOWED_SENDERS + Subject 以 [播客] 开头")
    except Exception as e:
        print(f"错误: {e}")
        traceback.print_exc()


async def run_once(verbose=False):
    loop_count = 0
    while True:
        loop_count += 1
        triggers = check_for_trigger_emails(verbose=verbose)

        if triggers:
            for uid, topic in triggers:
                await process_topic(topic)
        else:
            if verbose or loop_count == 1:
                log("  暂无触发邮件")

        await asyncio.sleep(POLL_INTERVAL)


async def run_daemon():
    log("=" * 60)
    log("  Any2Pod - 万物皆可播客")
    log(f"  GitHub: https://github.com/sangzhexianxian/Any2Pod")
    log(f"  邮箱: {EMAIL_ADDRESS if EMAIL_ENABLED else '(未配置)'}")
    log(f"  轮询间隔: {POLL_INTERVAL}秒")
    log("=" * 60)

    while True:
        try:
            await run_once()
        except Exception as e:
            log(f"[错误] {e}")
            traceback.print_exc()
        await asyncio.sleep(POLL_INTERVAL)

# ================================================================
# 入口
# ================================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Any2Pod — 万物皆可播客 | github.com/sangzhexianxian/Any2Pod"
    )
    parser.add_argument("--daemon", action="store_true", help="持续监听模式")
    parser.add_argument("--topic", type=str, default="", help="直接指定主题/文案生成播客")
    parser.add_argument("--url", type=str, default="", help="指定文章URL生成播客")
    parser.add_argument("--list", type=int, nargs="?", const=20, default=0,
                        help="列出最近N封邮件（诊断用）")
    parser.add_argument("--debug", action="store_true", help="详细调试模式")
    parser.add_argument("--reset", action="store_true", help="清除已处理记录")
    args = parser.parse_args()

    if args.reset:
        if os.path.exists(PROCESSED_UID_FILE):
            os.remove(PROCESSED_UID_FILE)
        print("已清除 processed_uids.txt")

    elif args.list:
        list_recent_emails(args.list)

    elif args.url:
        log(f"URL模式: {args.url}")
        asyncio.run(process_topic(args.url))

    elif args.topic:
        log(f"直接生成模式: {args.topic}")
        asyncio.run(process_topic(args.topic))

    elif args.daemon:
        asyncio.run(run_daemon())

    else:
        asyncio.run(run_once(verbose=args.debug))
