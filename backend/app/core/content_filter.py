import re
import unicodedata

from app.core.enums import ErrorCode
from app.core.errors import AppError

# Translate Chinese/financial digits so obfuscated phone numbers like "一三八..." are caught
_CN_DIGIT_TRANS = str.maketrans(
    "零〇一二三四五六七八九壹贰叁肆伍陆柒捌玖",
    "00123456789123456789",
)

# Detect China mainland mobile numbers even with short separators (e.g. 138-1234-5678)
_PHONE_RE = re.compile(r"(?<!\d)1[\s.\-_]{0,2}[3-9](?:[\s.\-_]{0,2}\d){9}(?!\d)")

# Detect explicit WeChat / QQ / Telegram / common Chinese euphemism contact bypass patterns
_CONTACT_HINT_RE = re.compile(
    r"(?:微信|微信号|威信|薇心|微心|v信|v号|vx|wx|wechat|绿泡泡|地球号|"
    r"扣扣|企鹅|企鹅号|qq|qq号|加我|联系我|电报|telegram|tg)"
    r"[\s:：\-_·•]*[A-Za-z0-9_.\-]{4,}",
    re.IGNORECASE,
)

# Legitimate anti-cheat disclaimers exempted before scanning sensitive terms
_LEGIT_ANTICHEAT_RE = re.compile(
    r"(?:拒绝|严禁|禁止|不接|拒接|杜绝|反对|无|非)(?:任何|一切)?(?:外挂|开挂|科技|脚本|透视|自瞄)"
)

# Basic disallowed keywords (cheating / fraud / illegal activity)
_SENSITIVE_WORDS: tuple[str, ...] = (
    "外挂",
    "开挂",
    "透视",
    "自瞄",
    "锁头挂",
    "科技代打",
    "脚本代打",
    "盗号",
    "洗号",
    "刷单",
    "赌博",
    "博彩",
    "洗钱",
)


def _normalize_for_scan(raw: str) -> str:
    # NFKC converts fullwidth digits/letters (e.g. １３８, ＶＸ) to standard ASCII
    return unicodedata.normalize("NFKC", raw)


def validate_public_text_field(label: str, text: str) -> None:
    """Validate a single public text field against contact-leak patterns and sensitive terms."""
    normalized = _normalize_for_scan(text)
    digit_normalized = normalized.translate(_CN_DIGIT_TRANS)

    if _PHONE_RE.search(digit_normalized) or _CONTACT_HINT_RE.search(normalized):
        raise AppError(
            code=ErrorCode.VALIDATION_ERROR,
            message=(
                f"{label}中禁止填写手机号、微信号或 QQ 号等联系方式，"
                "请将联系方式填入专用隐私栏（仅匹配后对当事双方可见）"
            ),
            status_code=400,
        )

    cleaned_for_words = _LEGIT_ANTICHEAT_RE.sub("", normalized.lower())
    for word in _SENSITIVE_WORDS:
        if word in cleaned_for_words:
            raise AppError(
                code=ErrorCode.VALIDATION_ERROR,
                message=f"{label}包含违规敏感词（{word}），请修改后再提交",
                status_code=400,
            )


def validate_public_task_text(*, title: str, description: str, reward_note: str) -> None:
    """Prevent contact leakage in public fields and block high-risk disallowed terms."""
    for label, text in (
        ("任务标题", title),
        ("任务描述", description),
        ("报酬说明", reward_note),
    ):
        validate_public_text_field(label, text)
