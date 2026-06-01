# 为 Any2Pod 做出贡献

感谢你的兴趣！本文档将指导你如何参与 Any2Pod 的开发。

## 开发环境搭建

```bash
git clone https://github.com/sangzhexianxian/Any2Pod.git
cd any2pod
pip install -r requirements.txt
cp .env.example .env
# 编辑 .env 填入测试用 API Key
```

## 代码规范

- 使用 UTF-8 编码
- 遵循 PEP 8 代码风格
- 注释和文档尽量用中英双语
- 提交前运行 `python main.py --topic "test"` 验证

## 提交 PR 流程

1. Fork 本仓库
2. 创建你的功能分支: `git checkout -b feature/amazing-feature`
3. 提交更改: `git commit -m '✨ feat: add amazing feature'`
4. 推送到远程: `git push origin feature/amazing-feature`
5. 向 `main` 分支提交 Pull Request

## Commit 规范

使用 [Conventional Commits](https://www.conventionalcommits.org/)：

- `✨ feat:` 新功能
- `🐛 fix:` Bug 修复
- `📝 docs:` 文档更新
- `🎨 style:` 代码格式化
- `♻️ refactor:` 重构
- `⚡ perf:` 性能优化
- `✅ test:` 测试

## 项目愿景

Any2Pod 的使命是 **让任何人都能在几分钟内将文字转化为专业的播客内容**。

欢迎以下方向的贡献：
- 新增输入格式支持（PDF、Markdown、Notion 等）
- 新增 AI 语音服务商适配
- 新增封面风格模板
- 多语言支持
- 性能优化
- 文档翻译
