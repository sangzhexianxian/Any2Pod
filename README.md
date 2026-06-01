<p align="center">
  <img src="https://img.shields.io/github/stars/sangzhexianxian/Any2Pod?style=for-the-badge&color=fedc45" alt="Stars">
  <img src="https://img.shields.io/github/license/sangzhexianxian/Any2Pod?style=for-the-badge&color=blue" alt="License">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python" alt="Python">
  <img src="https://img.shields.io/badge/Made_with-❤️-red?style=for-the-badge" alt="Made with love">
</p>

<h1 align="center">🎙️ Any2Pod</h1>
<h3 align="center">万物皆可播客 · Anything to Podcast</h3>

<p align="center">
  <b>一个主题 → AI 双人对话播客.mp3 + 封面.jpg + 字幕.srt + 爆款标题+标签</b>
  <br><br>
  支持中文 · AI 语音合成 · 自动封面生成 · 邮件驱动工作流
</p>

---

## 🚀 30 秒速览

```bash
# 1. 克隆 + 安装
git clone https://github.com/sangzhexianxian/Any2Pod.git && cd Any2Pod
pip install -r requirements.txt

# 2. 配置 API Key
cp .env.example .env
# 编辑 .env，填入你的火山引擎 & DeepSeek API Key

# 3. 一条命令生成播客
python main.py --topic "AI 能否取代程序员？2025 年真相揭秘"
```

**几分钟后，你会得到：**

| 产物 | 说明 |
|------|------|
| 🎧 `podcast_*.mp3` | AI 双人对话音频（清除了水印元数据） |
| 🖼️ `cover.jpg` | 1080×1920 竖版封面（AI 文生图+排版） |
| 📝 `podcast_*_full.srt` | 完整段落字幕（男/女标注） |
| 🔤 `podcast_*_word.srt` | 逐字精准字幕 |
| 📄 `podcast_*_script.txt` | 播客对话文案全文 |
| 📊 `podcast_*_metadata.json` | 发布元数据（标题/描述/#标签） |

> **一键导入剪映，直接发布抖音/视频号/小红书！**

---

## ✨ 为什么 Any2Pod 与众不同？

| 对比维度 | 传统播客制作 | **Any2Pod** |
|----------|-------------|-------------|
| 录制 | 需要两人、麦克风、安静环境 | 🤖 AI 自动生成双人对话 |
| 剪辑 | 手动修剪、降噪 | ✅ 自动处理（ffmpeg 清洗） |
| 字幕 | 人工校对 30分钟+ | ⚡ 自动生成中文字幕（句级别+逐字级别） |
| 封面 | 需要设计技能 | 🎨 AI 文生图 + 自动排版 |
| 标题/标签 | 需要运营头脑 | 🧠 DeepSeek 爆款标题+精准标签 |
| 发布 | 多步骤分散操作 | 📦 一封邮件搞定所有素材 |
| 耗时 | **2-4 小时** | ⏱️ **2-5 分钟** |

---

## 🎯 使用场景

| 场景 | 输入方式 | 示例 |
|------|---------|------|
| 📰 **文章转播客** | URL 链接 | `python main.py --url "https://mp.weixin.qq.com/s/xxx"` |
| 💡 **灵感转播客** | 一句话主题 | `python main.py --topic "超慢跑能减肥吗？"` |
| ✍️ **文案转播客** | 直接粘贴文案 | `python main.py --topic "完整文案内容..."` |
| 📧 **邮件驱动** | 发邮件触发 | 给配置邮箱发 `[播客] 主题` |

---

## 📦 安装与配置

### 前置依赖

- Python 3.10+
- [ffmpeg](https://ffmpeg.org/download.html)（音频转码）
- 以下 API Key（免费注册即可）：

| 服务 | 用途 | 注册地址 |
|------|------|---------|
| 火山引擎 · 豆包播客 TTS | AI 双人对话语音合成 | [console.volcengine.com](https://console.volcengine.com) |
| 火山引擎 · 豆包 Seedream | AI 封面图生成 | [console.volcengine.com](https://console.volcengine.com) |
| DeepSeek | 爆款标题/标签生成 | [platform.deepseek.com](https://platform.deepseek.com) |
| QQ邮箱（可选） | 邮件触发工作流 | [mail.qq.com](https://mail.qq.com) |

### 安装步骤

```bash
# 1. 克隆仓库
git clone https://github.com/sangzhexianxian/Any2Pod.git
cd Any2Pod

# 2. 安装 Python 依赖
pip install -r requirements.txt

# 3. 配置环境变量
cp .env.example .env
# 用文本编辑器打开 .env，填入你的 API Key（详见 .env.example 注释）
```

---

## 🎮 使用方法

### 命令行模式

```bash
# 直接输入主题
python main.py --topic "量子计算会改变世界吗？"

# 抓取微信公众号文章
python main.py --url "https://mp.weixin.qq.com/s/xxxxx"

# 输入完整文案（>80字自动识别）
python main.py --topic "你想展开讨论的完整内容..."

# 持续监听邮箱（daemon 模式）
python main.py --daemon

# 诊断工具：查看最近邮件
python main.py --list 10
```

### 邮件触发模式

发一封邮件到你的 QQ 邮箱：

```
主题：[播客] 核聚变能源离我们还有多远？
```

| 触发前缀 | 示例 |
|----------|------|
| `[播客]` 或 `【播客】` | `[播客] 人工智能会取代人类吗？` |
| `[podcast]` 或 `[PODCAST]` | `[podcast] Future of AI Agents` |

---

## 🏗️ 工作流架构

```
输入（主题/URL/文案）
    │
    ▼
┌─────────────────┐
│  🌐 URL? 抓取网页 │  ← BeautifulSoup 解析微信公众号等
└────────┬────────┘
    │
    ▼
┌─────────────────┐
│  🎙️ 豆包播客 TTS  │  ← WebSocket 实时生成双人对话
│  生成 MP3 + SRT  │     男声♂/女声♀ AI 主播
└────────┬────────┘
    │
    ▼
┌─────────────────┐
│  🎨 豆包 Seedream│  ← 文生图 AI 生成 9:16 背景
│  生成封面图      │     Pillow 叠加标题排版
└────────┬────────┘
    │
    ▼
┌─────────────────┐
│  🧠 DeepSeek     │  ← 生成爆款标题 + 短视频描述 + #
│  生成发布元数据   │     适配抖音/视频号/小红书
└────────┬────────┘
    │
    ▼
┌─────────────────┐
│  🔊 ffmpeg       │  ← 清除水印 & 元数据
│  音频转码清洗    │
└────────┬────────┘
    │
    ▼
   📩 一键打包
（邮件/本地文件/剪映导入）
```

---

## 📁 项目结构

```
any2pod/
├── main.py                    # 主入口（CLI + 邮件监听）
├── podcast_engine.py          # 豆包播客 TTS 引擎（WebSocket）
├── cover_generator.py         # 豆包 Seedream 封面生成
├── daemon.py                  # 守护进程（自动恢复）
├── requirements.txt           # Python 依赖
├── .env.example               # 环境变量模板
├── .gitignore
├── LICENSE                    # MIT License
├── output/                    # 生成产物目录（gitignored）
├── scripts/                   # 辅助脚本
└── tests/                     # 测试目录
```

---

## ❓ 常见问题

<details>
<summary><b>Q: 需要付费吗？</b></summary>
<p>火山引擎豆包提供 <b>免费额度</b>（每月数千次调用），DeepSeek 也提供免费额度。个人使用完全够用。</p>
</details>

<details>
<summary><b>Q: 生成质量如何？</b></summary>
<p>豆包播客 TTS 是目前中文 AI 语音合成的 SOTA 水平。对话自然流畅，有感情、有语气变化，几乎听不出是 AI。</p>
</details>

<details>
<summary><b>Q: 可以自定义主播音色吗？</b></summary>
<p>目前默认男声+女声双人对话模式。功能迭代中，敬请期待。</p>
</details>

<details>
<summary><b>Q: 支持其他语言吗？</b></summary>
<p>豆包播客 TTS 支持中文和英文。未来会支持更多语言。</p>
</details>

<details>
<summary><b>Q: 可以在 Linux/macOS 上运行吗？</b></summary>
<p>完全支持！字体会自动查找系统路径，Linux/macOS 只需确保中文字体可用。</p>
</details>

---

## 🤝 贡献

欢迎贡献！无论是功能建议、Bug 修复还是文档改进：

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/amazing`)
3. 提交更改 (`git commit -m 'Add amazing feature'`)
4. 推送到分支 (`git push origin feature/amazing`)
5. 提交 Pull Request

详见 [CONTRIBUTING.md](CONTRIBUTING.md)

---

## ⭐ Star 历史

如果你觉得这个项目有用，请给它一颗 Star ⭐！这是对我们最大的鼓励。

<a href="https://star-history.com/#sangzhexianxian/Any2Pod&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=sangzhexianxian/Any2Pod&type=Date&theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=sangzhexianxian/Any2Pod&type=Date" />
    <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=sangzhexianxian/Any2Pod&type=Date" />
  </picture>
</a>

---

## 📜 License

[MIT License](LICENSE) © Any2Pod Contributors

---

<p align="center">
  <sub>用 ❤️ 和 Python 打造 | 感谢 <a href="https://www.volcengine.com/">火山引擎</a> · <a href="https://www.deepseek.com/">DeepSeek</a> · <a href="https://ffmpeg.org/">FFmpeg</a></sub>
</p>
