# 图片信息自动识别工具

这是一个 Python 命令行程序：把图片放进去后，程序会先做 OCR 文本识别，再自动提取以下信息：

- 项目方名称
- 日期
- 报价金额
- 客户回复

## 适用场景

适合识别以下类型截图或图片：

- 微信聊天截图
- 邮件截图
- 报价单截图
- 项目沟通记录图片
- 含中文/英文文字的业务图片

## 安装

### 1. 安装 Python 依赖

```bash
pip install -r requirements.txt
```

### 2. 安装 Tesseract OCR

本程序默认使用 `pytesseract`，所以系统里还需要安装 Tesseract。

#### Ubuntu / Debian

```bash
sudo apt-get update
sudo apt-get install tesseract-ocr tesseract-ocr-chi-sim
```

#### macOS

```bash
brew install tesseract tesseract-lang
```

## 使用方法

```bash
python app.py ./example.png
```

如果你想输出 JSON：

```bash
python app.py ./example.png --json
```

如果你的图片主要是英文，可以指定语言：

```bash
python app.py ./example.png --lang eng
```

## 输出示例

```json
{
  "image": "quote.png",
  "project_name": "XX科技有限公司",
  "dates": ["2026-03-18", "2026年03月20日"],
  "quote_amounts": ["¥12,800元", "5000元"],
  "customer_reply": "可以，按这个报价推进",
  "raw_text": "... OCR 原文 ..."
}
```

## 实现思路

程序分两步：

1. 先对图片执行 OCR，拿到原始文字。
2. 再通过关键词 + 正则规则提取目标字段。

当前提取策略：

- **项目方名称**：优先找带有“项目方 / 项目名称 / 甲方 / 公司 / 客户”等关键词的行。
- **日期**：识别 `2026-03-20`、`2026/03/20`、`2026年03月20日` 等格式。
- **报价金额**：识别 `¥12800`、`￥12,800元`、`5000元`、`3万`、`2.5万元` 等格式。
- **客户回复**：优先找“客户回复 / 回复 / 反馈 / 确认”等关键词附近内容；如果没有，再尝试抓取“同意 / 可以 / 收到 / 拒绝”等典型答复。

## 注意事项

- OCR 识别效果强依赖图片清晰度。
- 如果截图内容很乱，建议先裁剪出核心区域再识别。
- 这是规则版提取器，适合快速自动化处理；如果你后续想做得更准，可以继续升级成：
  - Web 页面上传版
  - 批量识别整个文件夹
  - 接入大模型做更智能的信息抽取
