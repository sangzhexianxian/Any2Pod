# 播客工厂 - 部署运营指南

## 快速启动（三种方式）

### 方式一：双击 `start.bat`（最简单）
直接双击项目目录中的 `start.bat`，程序会在后台持续监听邮件，崩溃自动重启。

### 方式二：守护进程（推荐）
```bash
python daemon.py
```
比 start.bat 更稳定，具有：
- 日志自动归档（超过 5MB 自动备份）
- 渐进式重启退避（5s → 10s → 20s → ... → 最多5分钟）
- 子进程健康监控

### 方式三：注册为 Windows 服务（服务器长期运行）
下载 nssm（https://nssm.cc/download），然后执行：
```bash
nssm install PodcastFactory "C:\Users\admin\AppData\Local\Programs\Python\Python313\python.exe" "D:\视频创作\播客测试 - 2\daemon.py"
nssm set PodcastFactory AppDirectory "D:\视频创作\播客测试 - 2"
nssm set PodcastFactory DisplayName "播客工厂 - 邮件监听服务"
nssm set PodcastFactory Start SERVICE_AUTO_START
nssm start PodcastFactory
```
> 请根据实际 Python 路径和项目路径调整上述命令。

---

## 日常使用

给 `gca666@qq.com` 发一封邮件，主题写：

**方式一：输入主题**
```
[播客] 人工智能的未来发展趋势
```
主题为短文本（≤80字），AI 会自动展开成对话。

**方式二：输入完整文案**
```
[播客] （粘贴超过80字的长文案，AI 直接将其转为音频对话）
```

**方式三：输入文章 URL**
```
[播客] https://example.com/article/ai-trends-2025
```
程序会自动抓取网页内容（标题+正文），再生成播客。

> 邮箱前缀也支持：【播客】、[podcast]、[PODCAST]

几分钟后会收到回复邮件，包含：
- 播客封面图 .jpg（9:16 竖版，自动排版标题/副标题，可直接用于剪映封面）
- 播客音频 .mp3（已用 ffmpeg 清除元数据/水印，可安全导入剪映）
- 完整字幕 .srt + 逐字字幕 .srt
- 播客文案 .txt
- 发布元数据 .json（标题 / 短标题 / 视频描述含标签）

---

## 监控与维护

```bash
# 查看最近日志
type podcast.log

# 查看守护进程日志
type daemon.log

# 列出邮箱中的触发邮件（不处理）
python main.py --list 10

# 清除已处理记录（重置触发）
python main.py --reset

# 直接生成测试
python main.py --topic "测试话题"

# 停止 Windows 服务
nssm stop PodcastFactory
```

---

## 文件说明

| 文件 | 用途 |
|------|------|
| `main.py` | 主程序（邮件监听 + 播客生成） |
| `podcast_engine.py` | 豆包播客 API 引擎（含 ffmpeg 音频清洗） |
| `daemon.py` | 守护进程（崩溃自恢复） |
| `start.bat` | 一键启动脚本 |
| `requirements.txt` | Python 依赖（websockets / requests / beautifulsoup4） |
| `podcast.log` | 运行业务日志 |
| `daemon.log` | 守护进程日志 |
| `processed_uids.txt` | 已处理邮件记录 |
| `output/` | 生成文件输出目录 |
