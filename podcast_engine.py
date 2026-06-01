# -*- coding: utf-8 -*-
"""
Any2Pod - 播客引擎
基于豆包播客 TTS WebSocket API，实现双人 AI 对话播客生成。
支持生成 MP3 音频 + 段落/逐字 SRT 字幕。
"""

import asyncio
import json
import os
import struct
import subprocess
import time
import uuid

import websockets
from dotenv import load_dotenv

load_dotenv()

# ============ 配置（从环境变量读取）============
APP_ID = os.environ.get("VOLC_APP_ID", "")
ACCESS_TOKEN = os.environ.get("VOLC_ACCESS_TOKEN", "")
APP_KEY = os.environ.get("VOLC_APP_KEY", "")
RESOURCE_ID = "volc.service_type.10050"
ENDPOINT = "wss://openspeech.bytedance.com/api/v3/sami/podcasttts"

# ============ 协议 ============
PROTOCOL_VERSION = 0b0001; HEADER_SIZE = 0b0001
SERIAL_JSON = 0b0001; FLAG_WITH_EVENT = 0b100; FLAG_LAST_NO_SEQ = 0b10

class MsgType:
    FullClientRequest = 0b0001; AudioOnlyServer = 0b1011
    FullServerResponse = 0b1001; Error = 0b1111

class Event:
    StartConnection = 1; FinishConnection = 2
    ConnectionStarted = 50; ConnectionFinished = 52
    StartSession = 100; FinishSession = 102
    SessionStarted = 150; SessionFinished = 152; SessionFailed = 153
    UsageResponse = 154; PodcastRoundStart = 360
    PodcastRoundResponse = 361; PodcastRoundEnd = 362; PodcastEnd = 363


def _header(mt, f=0, s=SERIAL_JSON, c=0):
    return bytes([(PROTOCOL_VERSION << 4) | HEADER_SIZE, (mt << 4) | f, (s << 4) | c, 0])

def _optional(event=0, sid=None):
    d = bytearray()
    if event: d.extend(struct.pack(">i", event))
    if sid: b = sid.encode(); d.extend(struct.pack(">i", len(b))); d.extend(b)
    return bytes(d)

async def _send(ws, mt, pl, f=0, e=0, sid=None):
    d = bytearray(_header(mt, f)); d.extend(_optional(e, sid))
    d.extend(struct.pack(">i", len(pl))); d.extend(pl)
    await ws.send(bytes(d))

def _rs(data, offset):
    if offset + 4 > len(data): return None, offset
    sz = struct.unpack(">i", data[offset:offset+4])[0]; offset += 4
    if sz <= 0 or offset + sz > len(data): return None, offset
    return data[offset:offset+sz].decode("utf-8"), offset + sz

def _parse(data):
    if len(data) < 4: return None, None, None, None, None
    mt = (data[1] >> 4) & 0x0F; fl = data[1] & 0x0F; o = 4
    e = 0; sid = None; ec = 0; meta = None
    if fl & FLAG_WITH_EVENT:
        if o + 4 > len(data): return mt, None, None, None, None
        e = struct.unpack(">i", data[o:o+4])[0]; o += 4
    if mt == MsgType.Error:
        if o+4 <= len(data): ec = struct.unpack(">i", data[o:o+4])[0]; o += 4
        if o+4 <= len(data): psz = struct.unpack(">i", data[o:o+4])[0]; o += 4
        err_body = data[o:o+psz].decode("utf-8", errors="replace") if psz > 0 and o+psz <= len(data) else ""
        return mt, e, sid, f"error_code={ec} body={err_body}", None
    if e == Event.ConnectionStarted: sid, o = _rs(data, o)
    elif e in (Event.SessionStarted, Event.SessionFinished, Event.SessionFailed):
        sid, o = _rs(data, o); meta, o = _rs(data, o)
    elif e in (Event.PodcastRoundStart, Event.PodcastRoundEnd, Event.PodcastEnd, Event.UsageResponse):
        sid, o = _rs(data, o); meta, o = _rs(data, o)
    elif e == Event.PodcastRoundResponse: sid, o = _rs(data, o)
    pl = None
    if o+4 <= len(data): psz = struct.unpack(">i", data[o:o+4])[0]; o += 4; pl = data[o:o+psz] if psz > 0 and o+psz <= len(data) else None
    return mt, e, sid, meta, pl


# ============ 核心生成函数 ============

async def generate_podcast(topic: str, output_dir: str, progress_cb=None, max_retries=3):
    """
    生成播客音频 + SRT字幕。
    progress_cb(step, info) 用于实时反馈。
    返回: (audio_path, srt_full_path, srt_word_path, segments)
    """
    last_error = None
    for attempt in range(1, max_retries + 1):
        try:
            return await _generate_once(topic, output_dir, progress_cb)
        except Exception as e:
            last_error = e
            if attempt < max_retries and ("rpc error" in str(e) or "connection termination" in str(e) or "55000000" in str(e)):
                wait = 2 ** attempt
                if progress_cb:
                    progress_cb("retry", f"服务暂不可用，{wait}s后重试({attempt}/{max_retries})...")
                await asyncio.sleep(wait)
            else:
                raise
    raise last_error


async def _generate_once(topic: str, output_dir: str, progress_cb=None):
    ts = time.strftime("%Y%m%d_%H%M%S")
    os.makedirs(output_dir, exist_ok=True)
    audio_path = os.path.join(output_dir, f"podcast_{ts}.mp3")
    srt_full_path = os.path.join(output_dir, f"podcast_{ts}_full.srt")
    srt_word_path = os.path.join(output_dir, f"podcast_{ts}_word.srt")

    if progress_cb: progress_cb("connect", "正在连接豆包播客...")

    headers = {
        "X-Api-App-Id": APP_ID, "X-Api-App-Key": APP_KEY,
        "X-Api-Access-Key": ACCESS_TOKEN, "X-Api-Resource-Id": RESOURCE_ID,
        "X-Api-Connect-Id": str(uuid.uuid4()),
    }

    async with websockets.connect(ENDPOINT, additional_headers=headers,
                                  max_size=100_000_000, ping_interval=20) as ws:
        await _send(ws, MsgType.FullClientRequest, b"{}", f=FLAG_WITH_EVENT, e=Event.StartConnection)
        _, evt, _, _, _ = _parse(await ws.recv())
        if evt != Event.ConnectionStarted: raise RuntimeError("连接失败")

        if progress_cb: progress_cb("session", "创建播客会话...")

        sid = uuid.uuid4().hex
        req = json.dumps({
            "input_id": f"podcast_{int(time.time())}",
            "input_text": topic,
            "prompt_text": "",
            "action": 0,
            "use_head_music": False,
            "use_tail_music": False,
            "input_info": {"input_url": "", "return_audio_url": False, "only_nlp_text": False},
            "speaker_info": {"random_order": False},
            "audio_config": {"format": "mp3", "sample_rate": 24000, "speech_rate": 0},
        }).encode()
        await _send(ws, MsgType.FullClientRequest, req, f=FLAG_WITH_EVENT, e=Event.StartSession, sid=sid)
        _, evt, _, _, _ = _parse(await ws.recv())
        if evt != Event.SessionStarted: raise RuntimeError("会话失败")

        await _send(ws, MsgType.FullClientRequest, b"{}", f=FLAG_WITH_EVENT, e=Event.FinishSession, sid=sid)

        if progress_cb: progress_cb("generate", "AI正在生成双人对话播客...")

        audio_chunks = []
        segments = []
        cur_speaker = ""; cur_text = ""

        while True:
            data = await ws.recv()
            mt, evt, _, meta, pl = _parse(data)
            if mt == MsgType.Error:
                raise RuntimeError(f"服务端错误: {meta or '未知'}")
            if evt == Event.PodcastRoundStart and meta:
                info = json.loads(meta)
                if info.get("round_id", -1) >= 0:
                    cur_speaker = info.get("speaker", ""); cur_text = info.get("text", "")
                    if progress_cb: progress_cb("segment", {"speaker": cur_speaker, "text": cur_text[:40]})
            elif mt == MsgType.AudioOnlyServer and evt == Event.PodcastRoundResponse:
                if pl: audio_chunks.append(pl)
            elif evt == Event.PodcastRoundEnd and meta:
                info = json.loads(meta)
                st = info.get("start_time", 0); et = info.get("end_time", 0)
                if cur_text and cur_speaker:
                    words = _compute_word_timings(cur_text, st, et)
                    segments.append({"speaker": cur_speaker, "text": cur_text, "start": st, "end": et, "words": words})
                cur_text = ""; cur_speaker = ""
            elif evt == Event.PodcastEnd:
                if progress_cb: progress_cb("done_gen", f"生成完成({len(segments)}段)")
            elif evt == Event.UsageResponse and meta:
                if progress_cb: progress_cb("usage", json.loads(meta))
            elif evt == Event.SessionFinished:
                break

        await _send(ws, MsgType.FullClientRequest, b"{}", f=FLAG_WITH_EVENT | FLAG_LAST_NO_SEQ, e=Event.FinishConnection)

        if not audio_chunks: raise RuntimeError("未收到音频数据")

        full_audio = b"".join(audio_chunks)
        with open(audio_path, "wb") as f: f.write(full_audio)

        # ---- 音频二次转码：清除元数据和水印 ----
        if progress_cb: progress_cb("sanitize", "清理音频元数据...")
        audio_path = _sanitize_audio(audio_path)

        _build_srt(segments, srt_full_path)
        word_count = _build_word_srt(segments, srt_word_path)

        if progress_cb: progress_cb("saved", {
            "audio": audio_path, "srt": srt_full_path, "srt_word": srt_word_path,
            "size": os.path.getsize(audio_path), "segments": len(segments), "word_count": word_count,
            "duration": segments[-1]["end"] if segments else 0
        })

    return audio_path, srt_full_path, srt_word_path, segments


# ============ 音频清理 ============

def _sanitize_audio(input_path: str) -> str:
    """
    用 ffmpeg 二次转码音频：
    - 清空所有元数据（-map_metadata -1）
    - 重新编码音频流（清除隐写水印）
    - 统一为 MP3 128kbps / 44100Hz
    返回清理后的文件路径
    """
    base, ext = os.path.splitext(input_path)
    clean_path = f"{base}_clean{ext}"

    cmd = [
        "ffmpeg", "-y",
        "-i", input_path,
        "-map_metadata", "-1",
        "-c:a", "libmp3lame",
        "-b:a", "128k",
        "-ar", "44100",
        "-q:a", "2",
        "-map", "0:a",
        clean_path
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[音频清理] ffmpeg 失败: {result.stderr[:200]}")
        return input_path

    os.remove(input_path)
    os.rename(clean_path, input_path)
    return input_path


# ============ SRT 生成 ============

PUNCT_SET = set("，。！？、；：""''（）【】《》…—·,.:;!?\"'()[]{}|/-\\")


def _compute_word_timings(text: str, seg_start: float, seg_end: float):
    dur = seg_end - seg_start
    if dur <= 0: return []
    valid = [c for c in text if c.strip() and c not in PUNCT_SET]
    if not valid: valid = [c for c in text.strip()]
    if not valid: return []
    n = len(valid); tpc = dur / n
    result = []
    for ci, ch in enumerate(valid):
        cs = seg_start + ci * tpc; ce = seg_start + (ci + 1) * tpc
        if ci == n - 1: ce = seg_end
        result.append({"char": ch, "start": cs, "end": ce})
    return result


def _build_srt(segments, path):
    lines = []
    for i, seg in enumerate(segments, 1):
        lines.append(str(i))
        lines.append(f"{_fmt_srt(seg['start'])} --> {_fmt_srt(seg['end'])}")
        name = "女" if "female" in seg["speaker"] else "男"
        lines.append(f"{name}: {seg['text']}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as f: f.write("\n".join(lines))


def _build_word_srt(segments, path):
    lines = []; idx = 0
    for seg in segments:
        words = seg.get("words", [])
        if not words:
            words = _compute_word_timings(seg["text"], seg["start"], seg["end"])
        for w in words:
            idx += 1
            lines.append(str(idx))
            lines.append(f"{_fmt_srt(w['start'])} --> {_fmt_srt(w['end'])}")
            lines.append(w["char"])
            lines.append("")
    with open(path, "w", encoding="utf-8") as f: f.write("\n".join(lines))
    return idx


def _fmt_srt(sec):
    h = int(sec // 3600); m = int((sec % 3600) // 60); s = int(sec % 60)
    ms = int((sec % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def segments_to_script(segments):
    """将 segments 转为可读的播客文案"""
    lines = []
    for seg in segments:
        name = "女主播" if "female" in seg["speaker"] else "男主播"
        lines.append(f"【{name}】{seg['text']}")
    return "\n\n".join(lines)
