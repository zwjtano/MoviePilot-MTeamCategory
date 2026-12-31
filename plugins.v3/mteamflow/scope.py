"""MTeamFlow 的分类、授权清单和托管边界。GPL-3.0，2026 zwjtano。"""
import re
from datetime import datetime
from urllib.parse import urlsplit

from .catalog import CATEGORY, TZ, fetch, ident, parsedate, promotion, sites


def manifest(text):
    """一条授权对应一个明确的站点 ID 和一个经过核对的 BTIH。禁止通配符。"""
    entries = {}
    for line in (text or "").splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"\s*([1-9][0-9]{0,11})\s*[:：]\s*([0-9a-fA-F]{40})\s*", line)
        if not match or match[1] in entries or match[2].lower() in entries.values():
            raise ValueError("授权清单每行填写唯一的站点资源 ID 和 40 位 BTIH，以冒号分隔。")
        entries[match[1]] = match[2].lower()
    return entries


def valid_url(url):
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        return bool(parsed.scheme == "https" and not parsed.username and not parsed.password
                    and parsed.port in (None, 443)
                    and (host == "m-team.cc" or host.endswith(".m-team.cc")))
    except (TypeError, ValueError):
        return False


def page_id(url):
    if not url or not valid_url(url):
        return ""
    match = re.fullmatch(r"/detail/([1-9][0-9]{0,11})/?", urlsplit(url).path)
    return match[1] if match else ""


def allowed_rows(task, rows, rss_ids=None):
    """先核对分区及授权，再读取详情。来自 RSS 的链接不能直接成为下载地址。"""
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or ident(row.get("category")) != CATEGORY:
            continue
        key = ident(row.get("id"))
        if (not key or key in seen or (task.approved and key not in task.approved)
                or (rss_ids is not None and key not in rss_ids)):
            continue
        seen.add(key)
        yield key, row


def assessment(row, status, task):
    """只读结构化字段及精确标签。未知绝不落成 False，正向考核标记优先。"""
    labels = []
    for source in (row, status):
        for name in ("labelsNew", "labels"):
            values = source.get(name)
            if isinstance(values, str):
                values = [values]
            if not isinstance(values, list):
                continue
            for label in values:
                if isinstance(label, dict):
                    label = label.get("name") or label.get("label")
                if isinstance(label, str) and label.strip() and label.strip() not in labels:
                    labels.append(label.strip())
    markers = {re.sub(r"[\s_-]+", "", text.casefold()) for text in labels}
    positive = {"hr", "h&r", "hnr", "hitandrun", "hit&run", "強制做種", "强制做种"}
    negative = {"免hr", "免h&r", "免考核", "nohr", "noh&r", "nohitandrun"}
    has_duty = task.site_hr_active or bool(markers & positive)
    exempt = bool(markers & negative) or bool(task.non_hr_label and task.non_hr_label in labels)
    malformed = False
    for source in (row, status):
        for key, value in source.items():
            key = re.sub(r"[_-]", "", str(key).lower())
            if key not in {"hr", "ishr", "hnr", "ishnr", "hitandrun", "ishitandrun", "hitrun",
                            "hrrequired", "hitandrunrequired", "hrexempt", "ishrexempt"}:
                continue
            flag = str(value).strip().casefold()
            if flag not in {"0", "1", "true", "false", "yes", "no"}:
                malformed = True
                continue
            required = flag in {"1", "true", "yes"}
            if key in {"hrexempt", "ishrexempt"}:
                required = not required
            has_duty |= required
            exempt |= not required
    if has_duty:
        return True, "required", labels
    if malformed:
        return None, "invalid", labels
    if exempt:
        return False, "exempt", labels
    return None, "unmarked", labels


def candidates(task, rss, report, preview=None):
    """只调用宿主的授权站点和下载配方接口，失败时不回退到全站。"""
    from app.modules.indexer.spider.mtorrent import MTorrentSpider
    from app.schemas import TorrentInfo

    site = sites().get(str(task.site_id))
    if not site:
        raise ValueError("所选馒头站点不可用")
    rows = fetch(task.site_id)
    ids = {page_id(item.page_url) for item in rss} if rss is not None else None
    spider = MTorrentSpider(dict(site, api_domain="api.m-team.cc"))
    result = []
    now = datetime.now(TZ)
    report["source_count"] = len(rows)
    permitted = list(allowed_rows(task, rows, ids))
    for key, row in permitted:
        status = row.get("status")
        if not isinstance(status, dict) or not row.get("name"):
            report["reason_counts"]["缺少站点数据"] += 1
            continue
        promo, expiry = promotion(status, now)
        if promo in {"未知", "时间异常", "已过期"}:
            report["reason_counts"]["促销信息不可靠"] += 1
            continue
        created = parsedate(row.get("createdDate"))
        if not created and task.pubtime:
            report["reason_counts"]["缺少发布时间"] += 1
            continue
        duty, state, labels = assessment(row, status, task)
        counts = report.setdefault("hr_counts", {})
        counts[state] = counts.get(state, 0) + 1
        preview_only = False
        if task.hr == "yes" and duty is not False:
            if state != "unmarked" or not task.allow_unmarked or task.strict_admission:
                reason = {"required": "明确存在 H&R 或全站考核", "invalid": "考核字段无法解析",
                          "unmarked": "站点未标注 H&R"}[state]
                report["reason_counts"][reason] += 1
                if preview is None or state != "unmarked" or task.strict_admission or task.site_hr_active:
                    continue
                preview_only = True
        try:
            size, seeds, peers = int(row["size"]), int(status.get("seeders", 0)), int(status.get("leechers", 0))
            if size < 1 or min(seeds, peers) < 0:
                raise ValueError
        except (KeyError, ValueError, TypeError, OverflowError):
            if preview_only:
                preview.append(None)
            else:
                report["reason_counts"]["体积或人数异常"] += 1
            continue
        fields = dict(
            site=task.site_id, site_name=site.get("name"), site_ua=site.get("ua"),
            site_proxy=bool(site.get("proxy")), site_downloader=task.downloader,
            page_url=f"https://kp.m-team.cc/detail/{key}",
            title=str(row["name"]), description=str(row.get("smallDescr") or ""),
            size=size, seeders=seeds, peers=peers, labels=labels, hit_and_run=duty,
            pubdate=created.strftime("%Y-%m-%d %H:%M:%S") if created else None,
            freedate=expiry.strftime("%Y-%m-%d %H:%M:%S") if expiry else None,
            downloadvolumefactor=0 if promo in ("Free", "2×Free") else 1,
            uploadvolumefactor=2 if promo.startswith("2×") else 1,
            volume_factor=promo, category=CATEGORY,
        )
        if preview_only:
            preview.append(fields)
        else:
            result.append(TorrentInfo(**fields, enclosure=spider.get_download_url(key)))
    skipped = len(rows) - len(permitted)
    if skipped:
        report["reason_counts"]["首页范围核验未通过（含授权及 RSS）"] += skipped
    report["prefiltered_count"] = len(rows) - len(result)
    report["filtered_count"] = report["prefiltered_count"]
    return result


def exclusive(task, torrent_hash, labels):
    """移除清单项、失去唯一标签或出现其他用途标签时停止自动清理。"""
    return bool(task.enabled and task.allow_cleanup and not task.strict_admission
                and (not task.approved or torrent_hash.lower() in task.approved.values())
                and set(labels) == {task.brush_tag}
                and task.brush_tag not in {t.strip() for t in (task.delete_except_tags or "").split(",")})
