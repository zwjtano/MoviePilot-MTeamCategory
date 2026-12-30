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


def candidates(task, rss, report):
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
        labels = row.get("labelsNew") or []
        labels = [str(x) for x in labels] if isinstance(labels, list) else []
        hr_fields = [data[k] for data in (row, status)
                     for k in ("hitAndRun", "hit_and_run", "hr", "isHR") if k in data]
        # 无明确豁免的记录按有考核处理。
        exempt = bool(task.non_hr_label and task.non_hr_label in labels)
        exempt = (exempt or bool(hr_fields)) and all(str(v).lower() in {"false", "0"} for v in hr_fields)
        confirmed_hr = any(str(v).lower() in {"true", "1"} for v in hr_fields)
        if task.hr == "yes" and not exempt:
            report["reason_counts"]["考核未确认或存在 H&R"] += 1
            continue
        try:
            size, seeds, peers = int(row["size"]), int(status.get("seeders", 0)), int(status.get("leechers", 0))
            if size < 1 or min(seeds, peers) < 0:
                raise ValueError
        except (KeyError, ValueError, TypeError, OverflowError):
            report["reason_counts"]["体积或人数异常"] += 1
            continue
        result.append(TorrentInfo(
            site=task.site_id, site_name=site.get("name"), site_ua=site.get("ua"),
            site_proxy=bool(site.get("proxy")), site_downloader=task.downloader,
            page_url=f"https://kp.m-team.cc/detail/{key}", enclosure=spider.get_download_url(key),
            title=str(row["name"]), description=str(row.get("smallDescr") or ""),
            size=size, seeders=seeds, peers=peers, labels=labels, hit_and_run=False if exempt else (True if confirmed_hr else None),
            pubdate=created.strftime("%Y-%m-%d %H:%M:%S") if created else None,
            freedate=expiry.strftime("%Y-%m-%d %H:%M:%S") if expiry else None,
            downloadvolumefactor=0 if promo in ("Free", "2×Free") else 1,
            uploadvolumefactor=2 if promo.startswith("2×") else 1,
            volume_factor=promo, category=CATEGORY,
        ))
    skipped = len(rows) - len(permitted)
    if skipped:
        report["reason_counts"]["首页范围核验未通过（含授权及 RSS）"] += skipped
    return result


def exclusive(task, torrent_hash, labels):
    """移除清单项、失去唯一标签或出现其他用途标签时停止自动清理。"""
    return bool(task.enabled and task.allow_cleanup and not task.strict_admission
                and (not task.approved or torrent_hash.lower() in task.approved.values())
                and set(labels) == {task.brush_tag}
                and task.brush_tag not in {t.strip() for t in (task.delete_except_tags or "").split(",")})
