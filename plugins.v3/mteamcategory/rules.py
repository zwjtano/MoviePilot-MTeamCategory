"""对匿名化站点快照进行分类审计。所有时刻用 UTC+8 比较。"""
import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=8))
GIB = 1024 ** 3


class PreviewError(ValueError):
    """仅用于向管理员显示不含请求内容的错误。"""


def ident(value):
    text = str(value).strip()
    return text if re.fullmatch(r"[1-9][0-9]{0,11}", text) else ""


def number(value):
    text = str(value).strip()
    return int(text) if re.fullmatch(r"[0-9]{1,20}", text) else None


def parsedate(value):
    """接受秒、毫秒和 ISO 格式。无法解释时不推算到期日。"""
    try:
        n = number(value)
        if n is not None:
            return datetime.fromtimestamp(n / 1000 if n >= 10**11 else n, TZ)
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        return dt.astimezone(TZ) if dt.tzinfo else dt.replace(tzinfo=TZ)
    except (ValueError, TypeError, OverflowError, OSError):
        return None


@dataclass(frozen=True)
class Rule:
    mode: str
    ids: tuple[str, ...]
    free_only: bool
    hours: float
    low: float
    high: float
    seeders: int

    @classmethod
    def parse(cls, cfg):
        mode = cfg.get("mode", "normal")
        if mode not in ("normal", "adult"):
            raise PreviewError("请重新选择浏览分区。")
        ids = tuple(dict.fromkeys(filter(None, re.split(
            r"[,，\s]+", str(cfg.get("categories") or "").strip()))))
        if len(ids) > 20 or not all(ident(x) for x in ids):
            raise PreviewError("分类只能填写 1 至 20 个正整数 ID，也可以留空盘点。")
        try:
            h, low, high = (float(cfg.get(k, d)) for k, d in
                            (("hours", 0), ("low", 0), ("high", 0)))
        except (ValueError, TypeError, OverflowError):
            raise PreviewError("剩余时间和体积请填写非负数字。") from None
        seeds = number(cfg.get("seeders", 0))
        if (not all(math.isfinite(x) and 0 <= x <= 1_000_000 for x in (h, low, high))
                or seeds is None or (high and low > high)):
            raise PreviewError("请检查非负数值、做种人数和体积上下限。")
        return cls(mode, ids, cfg.get("free_only", True) is not False, h, low, high, seeds)


def promotion(status, now):
    """个人免流优先，其次全站促销，再看单种。过期或冲突时不计入免费。"""
    def read(discount, end):
        until = parsedate(end)
        if end not in (None, "") and not until:
            return "时间异常", None
        if until and until <= now:
            return "已过期", until
        label = {"FREE": "Free", "_2X_FREE": "2×Free", "2X_FREE": "2×Free",
                 "NORMAL": "普通", "_2X": "2×", "PERCENT_50": "50%",
                 "_2X_PERCENT_50": "2×50%", "PERCENT_30": "折扣",
                 "PERCENT_70": "折扣"}.get(str(discount).upper(), "未知")
        return label, until

    mall = status.get("mallSingleFree")
    if isinstance(mall, dict) and mall.get("status") == "ONGOING":
        return read("FREE", mall.get("endDate"))
    global_rule = status.get("promotionRule")
    if isinstance(global_rule, dict) and global_rule:
        return read(global_rule.get("discount"), global_rule.get("endTime"))
    return read(status.get("discount"), status.get("discountEndTime"))


@dataclass(frozen=True)
class Sample:
    category: str
    size: int | None
    seeds: int | None
    peers: int | None
    promo: str
    until: datetime | None

    def reason(self, rule, now):
        if not self.category:
            return "缺少分类"
        if not rule.ids:
            return "仅盘点"
        if self.category not in rule.ids:
            return "不在所选分类"
        if self.promo in ("未知", "时间异常", "已过期"):
            return "促销无效或未知"
        if rule.free_only and self.promo not in ("Free", "2×Free"):
            return "不免费"
        if rule.hours:
            if not self.until:
                return "截止时间未知"
            if self.until < now + timedelta(hours=rule.hours):
                return "剩余时间不足"
        if not self.size:
            return "缺少体积"
        if self.size < rule.low * GIB or (rule.high and self.size > rule.high * GIB):
            return "体积超限"
        if rule.seeders and (self.seeds is None or self.seeds < rule.seeders):
            return "做种数不足或未知"
        return "匹配"


def inspect_rows(rows, now):
    """丢弃标题、描述、地址等非统计字段。仅用资源 ID 在本页去重。"""
    seen, samples = set(), []
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = ident(row.get("id"))
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        status = row.get("status")
        status = status if isinstance(status, dict) else {}
        samples.append(Sample(ident(row.get("category")), number(row.get("size")),
                              number(status.get("seeders")), number(status.get("leechers")),
                              *promotion(status, now)))
    return samples
