"""只读分类查询和时间解析。与同仓库分类助手保持相同口径。"""
import re
from urllib.parse import urlsplit
from app.sdk.config import settings
from app.sdk.network import RequestUtils, SitesHelper
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=8))
GIB = 1024 ** 3
CATEGORY = "429"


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





API = "https://api.m-team.cc/api/torrent/"


def sites():
    result = {}
    for item in SitesHelper().get_indexers() or []:
        if not isinstance(item, dict) or item.get("is_active") is False:
            continue
        raw = str(item.get("domain") or "").strip()
        try:
            host = urlsplit(raw if "://" in raw else "//" + raw).hostname or ""
        except ValueError:
            continue
        key = ident(item.get("id"))
        if key and (host == "m-team.cc" or host.endswith(".m-team.cc")):
            result[key] = item
    return result


def fetch(site_id):
    """获取分区第一页，禁止跨域跳转和回显 HTTP 错误正文。"""
    site = sites().get(ident(site_id))
    if not site:
        raise PreviewError("请先在 MP 启用馒头站点，然后在插件设置中选择对应站点。")
    token = str(site.get("apikey") or "").strip()
    if not token or "\n" in token or "\r" in token:
        raise PreviewError("站点缺少可用的 API Key，请在 MP 站点管理中配置。")
    proxy = settings.PROXY if site.get("proxy") else None
    if site.get("proxy") and not proxy:
        raise PreviewError("站点要求使用代理，MP 暂未设置代理。未发送请求。")
    client = RequestUtils(headers={"x-api-key": token, "Content-Type": "application/json",
                                   "User-Agent": site.get("ua") or "MoviePilot/3"},
                          timeout=8, proxies=proxy, verify=True)

    def post(body):
        try:
            res = client.post_res(url=API + "search", json=body, allow_redirects=False)
            if res is None:
                raise PreviewError("无法连接馒头，请核对网络与代理。")
            if res.status_code == 429:
                raise PreviewError("站点限流，请稍后重试。")
            if res.status_code != 200:
                raise PreviewError("站点拒绝请求或暂不可用，请检查账号权限与网络。")
            payload = res.json()
            if not isinstance(payload, dict) or str(payload.get("code")) != "0":
                raise PreviewError("站点未返回成功结果，请检查密钥和分区权限。")
            return payload.get("data")
        except PreviewError:
            raise
        except Exception:
            raise PreviewError("网络异常或站点返回了无法解析的数据。") from None

    page = post({"mode": "adult", "categories": [CATEGORY], "visible": 1,
                 "pageNumber": 1, "pageSize": 50, "keyword": ""})
    if not isinstance(page, dict) or not isinstance(page.get("data"), list):
        raise PreviewError("站点列表结构已变更，本次未进行分类。")
    return page["data"][:50]


