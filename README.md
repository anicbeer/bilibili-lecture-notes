# B站字幕转教学讲义 (bilibili-lecture-notes)

一个 Claude Code Skill，用于根据 Bilibili 视频的 BV 号获取字幕，并生成结构化的教学讲义。

## 功能

- 根据 BV 号自动获取 B站视频字幕（支持中文优先）
- **支持多P视频**：默认下载所有分P字幕，也可指定单个分P
- 将字幕文本转换为专业、结构化的 Markdown 教学讲义
- 支持需要登录的视频（通过 SESSDATA Cookie）



## 文件结构

```
.
├── SKILL.md                          # Skill 定义与 Prompt 模板
├── README.md                         # 本文件
├── scripts/
│   └── fetch_bilibili_subtitle.py    # B站字幕获取脚本
└── examples/
    └── 实测Codex大更新太夯了_讲义.md  # 示例讲义
```

## 使用方法
### 获取 SESSDATA

1. 登录 [B站网页版](https://www.bilibili.com)
2. 按 `F12` 打开开发者工具 → Application/应用 → Cookies → `https://www.bilibili.com`
3. 找到 `SESSDATA` 的值并复制
<img width="1900" height="714" alt="屏幕截图 2026-04-18 212859" src="https://github.com/user-attachments/assets/4ba4a2de-df41-458b-ba53-947fea628b42" />



### 获取字幕

```bash
# 下载所有分P的字幕
python scripts/fetch_bilibili_subtitle.py <BV号> [--cookie SESSDATA值]

# 仅下载指定分P（从1开始计数）
python scripts/fetch_bilibili_subtitle.py <BV号> --page 2 [--cookie SESSDATA值]
```

脚本输出 JSON，包含视频元信息和各分P的字幕（`pages` 数组），每个元素有 `page`、`page_title`、`text` 等字段。

### 生成讲义

将获取到的字幕 JSON 交给 LLM（如 Claude），按照 `SKILL.md` 中的讲义生成规范转换为 Markdown 教学讲义。若分P数量较多，可分批次生成再合并。
=======
进入你的agent，告诉你的agent 你的b站 sessdata ，和你想要的b站bv号。
<img width="1435" height="507" alt="屏幕截图 2026-04-18 210758" src="https://github.com/user-attachments/assets/49dc7c5e-ba51-4418-9cc1-199b165092c7" />
<img width="1022" height="954" alt="屏幕截图 2026-04-18 210908" src="https://github.com/user-attachments/assets/2970e6fb-5085-4c17-8db4-61300acfe68d" />


## 许可证

MIT
