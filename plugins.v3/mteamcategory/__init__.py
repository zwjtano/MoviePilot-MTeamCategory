"""馒头分类助手，使用 MoviePilot V3 原生 Vuetify 表单和只读详情页。"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import median
from threading import Lock
from time import monotonic

from app.sdk.plugin import _PluginBase

from .rules import GIB, TZ, PreviewError, Rule, inspect_rows
from .source import example, fetch, sites

DEFAULTS = dict(enabled=False, demo=True, site="", mode="normal", categories="",
                free_only=True, hours=0, low=0, high=0, seeders=0)


def node(component, children=None, **props):
    return {"component": component, "props": props,
            **({"content": children} if children is not None else {})}


def alert(text, kind="info"):
    return {**node("VAlert", type=kind, variant="tonal", **{"class": "mb-3"}), "text": text}


def grid(items, width=6):
    return node("VRow", [node("VCol", [item], cols=12, sm=width) for item in items],
                dense=True, **{"class": "mb-2"})


def tile(title, text, color="primary"):
    return node("VCard", title=title, text=text, variant="tonal", color=color,
                **{"class": "h-100"})


def panel(title, entries):
    return node("VCard", [node("VList", [
        node("VListItem", title=a, subtitle=b, lines="two") for a, b in entries
    ], density="compact")], title=title, variant="outlined", **{"class": "mt-3"})


def dashboard(rule, raw, names, now, demo):
    samples = inspect_rows(raw, now)
    scope = "成人区" if rule.mode == "adult" else "普通区"
    top = "模拟数据 · 未连接站点" if demo else f"馒头 · {scope} · 首页样本"
    page = [alert(f"{top}　{now:%m-%d %H:%M} UTC+8　仅预览，不下载或删种。")]
    if not samples:
        return page + [alert("此页没有可分析的记录，请检查所选分区与访问权限。", "warning")]
    reasons = [s.reason(rule, now) for s in samples]
    hits = reasons.count("匹配")
    doubles = sum(s.promo == "2×Free" for s in samples)
    free = sum(s.promo == "Free" for s in samples) + doubles
    unknown = sum(not s.category for s in samples)
    page.append(grid([tile(str(len(samples)), "本页样本"),
                      tile(str(free), f"免费含双倍 {doubles} 条", "success"),
                      tile(str(hits) if rule.ids else "—", "规则匹配", "info"),
                      tile(str(unknown), "缺少分类", "warning" if unknown else "secondary")], 3))
    if not rule.ids:
        hint = "当前只盘点分类。可在设置中填写下方 ID 试算，多个 ID 用逗号分隔。"
        if demo:
            hint += " 试填 9001 和最低剩余 6 小时，可匹配 2 条模拟记录。"
        page.append(alert(hint))
    else:
        page.append(alert(f"分类 {', '.join(rule.ids)}　"
                          f"{'仅免费' if rule.free_only else '所有已识别促销'}　"
                          f"剩余 ≥ {rule.hours:g} 小时　体积 {rule.low:g} ～ "
                          f"{rule.high or '不限'} GiB　做种 ≥ {rule.seeders} 人"))
    buckets = defaultdict(list)
    for s, reason in zip(samples, reasons):
        buckets[s.category].append((s, reason))
    if any(k and k not in names for k in buckets):
        page.append(alert("部分分类没有名称，按原始 ID 展示。未根据标题猜测分类。", "warning"))
    groups = []
    for key, group in sorted(buckets.items(), key=lambda pair: -len(pair[1])):
        title = f"#{key}　{names.get(key, '未命名')}" if key else "缺少 ID"
        sizes = [s.size for s, _ in group if s.size]
        mid = f"{median(sizes)/GIB:.2f} GiB" if sizes else "未知"
        nfree = sum(s.promo in ("Free", "2×Free") for s, _ in group)
        matches = sum(r == "匹配" for _, r in group)
        groups.append((f"{title}　·　{len(group)} 条",
                       f"免费 {nfree}　匹配 {matches}　体积中位数 {mid}"))
    page.append(panel("分类分布", groups))
    missing = [k for k in rule.ids if k not in buckets]
    if missing:
        page.append(alert("本页未出现分类 " + ", ".join(missing) + "。未对全站作推断。", "warning"))
    page.append(panel("筛选结果 · 每条只计首个原因",
                      [(k, f"{v} 条　{v / len(samples):.0%}") for k, v in Counter(reasons).most_common()]))
    rows = []
    for i, (record, reason) in enumerate(zip(samples, reasons), 1):
        size = f"{record.size/GIB:.2f} GiB" if record.size else "未知体积"
        end = "无截止信息"
        if record.until:
            mins = int((record.until - now).total_seconds() // 60)
            end = f"剩余 {mins//60} 时 {mins%60} 分" if mins >= 0 else "过期"
        seeds = record.seeds if record.seeds is not None else "—"
        peers = record.peers if record.peers is not None else "—"
        rows.append((f"{i:02d}　#{record.category or '?'}　{record.promo}　·　{reason}",
                     f"{size}　做种 {seeds}　下载 {peers}　{end}"))
    page.append(panel("匿名明细 · 按站点返回顺序", rows))
    return page


class MTeamCategory(_PluginBase):
    """只读审核。不开后台任务、不注册 API、不保存站点响应。"""
    plugin_name = "馒头分类助手"
    plugin_desc = "按原始分类 ID 核对分区、免费时长和筛选原因，只展示匿名统计。"
    plugin_icon = "mteamcategory.png"
    plugin_version = "1.0.0"
    plugin_author = "zwjtano"
    author_url = "https://github.com/zwjtano"
    plugin_config_prefix = "mteamcategory_"
    plugin_order = 50
    auth_level = 2

    def __init__(self):
        super().__init__()
        self._guard = Lock()
        self._cfg = DEFAULTS.copy()
        self._cache = None

    def init_plugin(self, config=None):
        """保存设置时不访问网络，清空旧页面。"""
        with self._guard:
            self._cfg = {k: (config or {}).get(k, v) for k, v in DEFAULTS.items()}
            self._cache = None

    def get_state(self):
        return self._cfg["enabled"] is True

    @staticmethod
    def get_command():
        return []

    def get_api(self):
        return []

    def get_form(self):
        try:
            options = [{"title": f"馒头 · 站点 {k}", "value": k} for k in sites()]
        except Exception:
            options = []
        def control(kind, name, label, **params):
            return node("V" + kind, model=name, label=label, **params)

        return [node("VForm", [
            grid([control("Switch", "enabled", "启用助手"),
                  control("Switch", "demo", "使用模拟数据")]),
            alert("首次使用保留模拟数据。关闭模拟后，打开详情才会使用 MP 内已配置的馒头 API Key 读取一页数据。"
                  "仅展示统计，五分钟内复用预览。不会连接下载器。"),
            grid([control("Select", "site", "MP 站点", items=options),
                  control("Select", "mode", "浏览分区", items=[
                      {"title": "普通区", "value": "normal"},
                      {"title": "成人区", "value": "adult"}])]),
            control("TextField", "categories", "分类 ID（留空只盘点，多个用逗号分隔）",
                    placeholder="先在详情中核对 ID"),
            grid([control("Switch", "free_only", "仅免费（含双倍免费）"),
                  control("TextField", "hours", "最低剩余促销小时（0 不限）", type="number", min=0),
                  control("TextField", "low", "最小体积（GiB）", type="number", min=0),
                  control("TextField", "high", "最大体积（GiB，0 不限）", type="number", min=0),
                  control("TextField", "seeders", "最低做种人数（0 不限）", type="number", min=0)]),
            alert("过滤规则仅在本插件中试算。免费仅指流量优惠。选择分区前请确认账号拥有对应访问权限。")
        ])], DEFAULTS.copy()

    def get_page(self):
        """管理员打开详情时按需读取；并发访问共用一次请求。"""
        with self._guard:
            if not self.get_state():
                return [alert("助手未启用。请先在设置中打开「启用助手」，可保留模拟数据试用。")]
            if self._cache and self._cache[0] > monotonic():
                return self._cache[1]
            try:
                rule = Rule.parse(self._cfg)
                demo = self._cfg["demo"] is not False
                rows, names = example() if demo else fetch(self._cfg["site"], rule)
                now = datetime.now(TZ)
                if demo:
                    for row in rows:
                        hours = row["status"].pop("demoHours")
                        if hours:
                            row["status"]["discountEndTime"] = (now + timedelta(hours=hours)).isoformat()
                page = dashboard(rule, rows, names, now, demo)
            except PreviewError as exc:
                page = [alert(str(exc), "warning")]
            except Exception:
                page = [alert("预览失败。请检查 MP 版本、站点配置和返回格式。", "error")]
            self._cache = monotonic() + 300, page
            return page

    def stop_service(self):
        self.init_plugin()
