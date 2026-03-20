from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable, Optional


PROJECT_HINTS = [
    "项目方",
    "项目名称",
    "甲方",
    "公司",
    "客户",
    "单位",
    "品牌",
    "企业",
    "名称",
]
CUSTOMER_REPLY_HINTS = [
    "客户回复",
    "客户反馈",
    "回复",
    "反馈",
    "答复",
    "确认",
    "同意",
    "拒绝",
    "可以",
    "没问题",
    "不行",
    "收到",
]
CURRENCY_TOKENS = ("¥", "￥", "$", "usd", "rmb", "cny", "元", "人民币", "报价")
DATE_PATTERNS = [
    re.compile(r"\b(20\d{2}[-/.年](?:0?[1-9]|1[0-2])[-/.月](?:0?[1-9]|[12]\d|3[01])日?)\b"),
    re.compile(r"\b((?:0?[1-9]|[12]\d|3[01])[-/](?:0?[1-9]|1[0-2])[-/]20\d{2})\b"),
]
AMOUNT_PATTERN = re.compile(
    r"((?:¥|￥|\$)?\s?(?:人民币)?\s?\d{1,3}(?:[,，]\d{3})*(?:\.\d{1,2})?\s?(?:元|万元|万|usd|rmb|cny|美元)?)",
    re.IGNORECASE,
)


@dataclass
class ExtractionResult:
    image: str
    project_name: Optional[str]
    dates: list[str]
    quote_amounts: list[str]
    customer_reply: Optional[str]
    raw_text: str


def normalize_text(text: str) -> str:
    text = text.replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text_from_image(image_path: Path, lang: str) -> str:
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("缺少 Pillow，请先执行: pip install -r requirements.txt") from exc

    try:
        import pytesseract
    except ImportError as exc:
        raise RuntimeError("缺少 pytesseract，请先执行: pip install -r requirements.txt") from exc

    try:
        image = Image.open(image_path)
    except FileNotFoundError as exc:
        raise RuntimeError(f"图片不存在: {image_path}") from exc

    try:
        return pytesseract.image_to_string(image, lang=lang)
    except pytesseract.pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError(
            "系统未安装 Tesseract OCR。\n"
            "Ubuntu/Debian 可执行: sudo apt-get install tesseract-ocr tesseract-ocr-chi-sim"
        ) from exc


def lines_of(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def score_project_line(line: str) -> int:
    score = 0
    if any(hint in line for hint in PROJECT_HINTS):
        score += 3
    if 2 <= len(line) <= 40:
        score += 1
    if re.search(r"公司|集团|科技|传媒|有限|工作室|事务所|项目", line):
        score += 2
    return score


def clean_label_value(line: str) -> str:
    return re.sub(r"^[^:：]{0,12}[:：]\s*", "", line).strip(" -：:")


def extract_project_name(text: str) -> Optional[str]:
    candidates: list[tuple[int, str]] = []
    for line in lines_of(text):
        score = score_project_line(line)
        if score <= 0:
            continue
        value = clean_label_value(line)
        if value:
            candidates.append((score, value))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item[0], len(item[1])))
    return candidates[0][1]


def extract_dates(text: str) -> list[str]:
    dates: list[str] = []
    for pattern in DATE_PATTERNS:
        dates.extend(match.group(1) for match in pattern.finditer(text))
    return list(dict.fromkeys(dates))


def parse_amount_value(raw: str) -> Optional[Decimal]:
    normalized = raw.lower().replace("人民币", "").replace("元", "").replace("usd", "").replace("rmb", "").replace("cny", "")
    normalized = normalized.replace("¥", "").replace("￥", "").replace("$", "")
    normalized = normalized.replace(",", "").replace("，", "").strip()
    multiplier = Decimal("1")
    if normalized.endswith("万元"):
        multiplier = Decimal("10000")
        normalized = normalized[:-2]
    elif normalized.endswith("万"):
        multiplier = Decimal("10000")
        normalized = normalized[:-1]
    try:
        return Decimal(normalized) * multiplier
    except InvalidOperation:
        return None


def extract_quote_amounts(text: str) -> list[str]:
    results: list[tuple[Decimal, str]] = []
    for match in AMOUNT_PATTERN.finditer(text):
        raw = match.group(1).strip()
        if not any(token in raw.lower() for token in CURRENCY_TOKENS) and len(raw) < 4:
            continue
        value = parse_amount_value(raw)
        if value is None:
            continue
        results.append((value, raw))
    deduped: list[str] = []
    seen = set()
    for _, raw in sorted(results, key=lambda item: item[0], reverse=True):
        if raw not in seen:
            deduped.append(raw)
            seen.add(raw)
    return deduped


def extract_customer_reply(text: str) -> Optional[str]:
    all_lines = lines_of(text)
    for index, line in enumerate(all_lines):
        if any(hint in line for hint in CUSTOMER_REPLY_HINTS):
            value = clean_label_value(line)
            if value != line and value:
                return value
            next_lines = all_lines[index + 1 : index + 3]
            if next_lines:
                return " ".join(next_lines)

    positive_or_negative = [
        line
        for line in all_lines
        if re.search(r"(同意|可以|没问题|确认|收到|安排|拒绝|不行|再考虑|暂缓)", line)
    ]
    return positive_or_negative[0] if positive_or_negative else None


def analyze_image(image_path: Path, lang: str) -> ExtractionResult:
    raw_text = normalize_text(extract_text_from_image(image_path, lang=lang))
    return ExtractionResult(
        image=str(image_path),
        project_name=extract_project_name(raw_text),
        dates=extract_dates(raw_text),
        quote_amounts=extract_quote_amounts(raw_text),
        customer_reply=extract_customer_reply(raw_text),
        raw_text=raw_text,
    )


def format_pretty(result: ExtractionResult) -> str:
    rows = [
        ("图片", result.image),
        ("项目方名称", result.project_name or "未识别"),
        ("日期", "、".join(result.dates) if result.dates else "未识别"),
        ("报价金额", "、".join(result.quote_amounts) if result.quote_amounts else "未识别"),
        ("客户回复", result.customer_reply or "未识别"),
    ]
    width = max(len(key) for key, _ in rows)
    body = [f"{key:<{width}} : {value}" for key, value in rows]
    body.append("\n--- OCR 原文 ---")
    body.append(result.raw_text or "(空)")
    return "\n".join(body)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="识别图片中的项目方名称、日期、报价金额和客户回复")
    parser.add_argument("image", type=Path, help="待识别图片路径")
    parser.add_argument("--lang", default="chi_sim+eng", help="Tesseract 语言包，默认 chi_sim+eng")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    return parser


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        result = analyze_image(args.image, lang=args.lang)
    except RuntimeError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    else:
        print(format_pretty(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
