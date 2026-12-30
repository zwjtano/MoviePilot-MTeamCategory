"""只允许查询分类字典及单页元数据。密钥始终由 MoviePilot 站点管理。"""
import re
from urllib.parse import urlsplit

from app.sdk.config import settings
from app.sdk.network import RequestUtils, SitesHelper

from .rules import PreviewError, ident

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


def catalog(data):
    """字典只用于显示标签，不用于推测或改写分类 ID。"""
    if isinstance(data, dict):
        data = data.get("data", data.get("list", []))
    if not isinstance(data, list):
        return {}
    names = {}
    for entry in data:
        if not isinstance(entry, dict):
            continue
        key = ident(entry.get("id"))
        name = str(entry.get("name") or entry.get("nameChs") or "").strip()
        if key and re.fullmatch(r"[\w \u3400-\u9fff/·.()+（）&-]{1,40}", name):
            names[key] = name
    return names


def fetch(site_id, rule):
    """仅在启用且管理员打开详情时调用，禁止跨域跳转和回显 HTTP 错误正文。"""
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

    def post(action, body):
        try:
            res = client.post_res(url=API + action, json=body, allow_redirects=False)
            if res is None:
                raise PreviewError("无法连接馒头，请核对网络与代理。")
            if res.status_code == 429:
                raise PreviewError("站点限流，请稍后再打开详情。")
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

    page = post("search", {"mode": rule.mode, "categories": [], "visible": 1,
                           "pageNumber": 1, "pageSize": 50, "keyword": ""})
    if not isinstance(page, dict) or not isinstance(page.get("data"), list):
        raise PreviewError("站点列表结构已变更，本次未进行分类。")
    try:
        names = catalog(post("categoryList", {})) if page["data"] else {}
        names = {k: v for k, v in names.items() if token not in v}
    except PreviewError:
        names = {}
    return page["data"][:50], names


def example():
    """完全虚构的分类和记录，便于在没有账号时校验筛选行为。"""
    rows = []
    for idx, (cat, gb, seeds, peers, promo, hours) in enumerate([
        (9001, 2, 14, 4, "FREE", 12), (9001, 5, 8, 3, "_2X_FREE", 8),
        (9001, 1, 7, 0, "NORMAL", None), (9001, 4, 1, 0, "FREE", 1),
        (9002, 9, 17, 3, "FREE", 10), (None, 1, 0, 0, "FREE", None),
    ], 1):
        rows.append({"id": idx, "category": cat, "size": gb * 1024**3,
                     "status": {"discount": promo, "seeders": seeds, "leechers": peers,
                                "demoHours": hours}})
    return rows, {"9001": "示例甲", "9002": "示例乙"}
