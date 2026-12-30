"""使用临时 SDK 替身离线运行。测试不需要账号或网络。"""
import importlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def env(monkeypatch):
    calls, replies = [], []
    site = {"id": 7, "domain": "https://kp.m-team.cc/", "apikey": "fake-value-only"}
    settings = SimpleNamespace(PROXY=None)

    class Request:
        def __init__(self, **kwargs):
            assert kwargs["verify"] and kwargs["headers"]["x-api-key"] == site["apikey"]
            assert "cookies" not in kwargs

        def post_res(self, url, json, allow_redirects):
            assert not allow_redirects
            assert url.startswith("https://api.m-team.cc/api/torrent/")
            calls.append((url.split("/")[-1], json))
            response = replies.pop(0)
            if isinstance(response, Exception):
                raise response
            code, data = response
            return SimpleNamespace(status_code=code, json=lambda: data)

    for name in ("app", "app.sdk", "app.sdk.config", "app.sdk.plugin",
                 "app.sdk.network", "app.plugins"):
        mod = ModuleType(name)
        mod.__path__ = [str(ROOT / "plugins.v3")] if name == "app.plugins" else []
        monkeypatch.setitem(sys.modules, name, mod)
    sys.modules["app.sdk.config"].settings = settings
    sys.modules["app.sdk.plugin"]._PluginBase = object
    network = sys.modules["app.sdk.network"]
    network.RequestUtils = Request
    network.SitesHelper = lambda: SimpleNamespace(get_indexers=lambda: [site])
    key = "app.plugins.mteamcategory"
    previous = {k: sys.modules.pop(k) for k in list(sys.modules)
                if k == key or k.startswith(key + ".")}
    try:
        m = importlib.import_module(key)
        yield SimpleNamespace(m=m, app=m.MTeamCategory(), calls=calls, site=site,
                              replies=replies, rules=sys.modules[key + ".rules"])
    finally:
        for k in list(sys.modules):
            if k == key or k.startswith(key + "."):
                sys.modules.pop(k)
        sys.modules.update(previous)


def text(page):
    return json.dumps(page, ensure_ascii=False)


def live(env, **kwargs):
    env.app.init_plugin(dict(enabled=True, live429=True, site="7", **kwargs))


def test_metadata_and_settings_do_not_leak(env):
    metadata = json.loads((ROOT / "package.v3.json").read_text("utf-8"))["MTeamCategory"]
    for attr, key in [("plugin_version", "version"), ("plugin_name", "name"),
                      ("plugin_icon", "icon"), ("plugin_author", "author"),
                      ("plugin_desc", "description"), ("auth_level", "level")]:
        assert getattr(env.app, attr) == metadata[key]
    assert (ROOT / "icons" / metadata["icon"]).is_file()
    form, defaults = env.app.get_form()
    assert env.site["apikey"] not in text(form)
    assert not defaults["enabled"] and not defaults["live429"]
    assert not env.app.get_state() and not env.app.get_api()
    assert "未启用" in text(env.app.get_page()) and not env.calls


def test_demo_and_lifecycle(env):
    env.app.init_plugin({"enabled": True})
    assert "离线模拟" in text(env.app.get_page())
    env.app.init_plugin({"enabled": True, "hours": 6})
    page = text(env.app.get_page())
    assert "2 条　50%" in page and "高清无码 #429" in page and "剩余时间不足" in page
    assert "2×Free" in page and "不免费" in page and not env.calls
    env.app.stop_service()
    assert not env.app.get_state()


@pytest.mark.parametrize("config", [{"low": 9, "high": 3}, {"hours": "nan"},
    {"low": -1}, {"hours": "oops"}, {"seeders": "-2"}, {"high": "inf"},
    {"seeders": 2.5}])
def test_invalid_config_skips_network(env, config):
    live(env, **config)
    assert env.app.get_page()[0]["props"]["type"] == "warning"
    assert not env.calls


def test_live_query_no_download_no_titles_and_cache(env):
    live(env, mode="normal", categories="401,430")
    row = {"id": "78", "category": 429, "name": "private-title", "size": "500",
           "status": {"discount": "FREE", "seeders": 12}}
    rows = [dict(row, category=430), row, row, dict(row, id=79, category=None)]
    env.replies.append((200, {"code": "0", "data": {"data": rows}}))
    result = text(env.app.get_page())
    assert result == text(env.app.get_page())
    assert "#429" in result and "#430" not in result and "1 条　100%" in result
    assert "private-title" not in result and env.site["apikey"] not in result
    assert env.calls == [("search", {"mode": "adult", "categories": ["429"],
                                     "visible": 1, "pageNumber": 1, "pageSize": 50, "keyword": ""})]


def test_old_config_cannot_change_scope_or_start_live_query(env):
    env.app.init_plugin({"enabled": True, "demo": False, "mode": "normal",
                         "site": "7", "categories": "401,402"})
    assert "离线模拟" in text(env.app.get_page())
    form, model = env.app.get_form()
    assert "categories" not in model and "mode" not in model
    assert "浏览分区" not in text(form)
    assert not env.calls


@pytest.mark.parametrize("override", [{"domain": "m-team.cc.example.net"}, {"proxy": True},
                                      {"apikey": ""}, {"is_active": False}])
def test_untrusted_or_unusable_site(env, override):
    env.site.update(override)
    live(env)
    assert env.app.get_page()[0]["props"]["type"] == "warning"
    assert not env.calls


@pytest.mark.parametrize("response", [(429, {}), (302, {}), (200, {"code": 3}),
                                      (200, {"code": "0", "data": {}}),
                                      RuntimeError("fake-value-only")])
def test_errors_are_cached_and_redacted(env, response):
    live(env)
    env.replies.append(response)
    for _ in range(2):
        page = env.app.get_page()
        assert page[0]["props"]["type"] == "warning"
        assert env.site["apikey"] not in text(page)
    assert len(env.calls) == 1


@pytest.mark.parametrize("category", [430, "426", "4290", "0429", None, [], {"id": 429}, 429.0])
def test_rejects_wrong_categories_even_when_title_matches(env, category):
    live(env)
    row = {"id": 9, "category": category, "name": "高清无码 #429",
           "status": {"discount": "FREE"}}
    env.replies.append((200, {"code": 0, "data": {"data": [row]}}))
    page = text(env.app.get_page())
    assert "本页未返回可确认属于 429" in page and "匿名明细" not in page
    assert len(env.calls) == 1


def test_string_id(env):
    assert len(env.rules.inspect_rows([{"category": "429"}], NOW)) == 1


def test_promotions_and_times(env):
    promo = env.rules.promotion
    assert promo({"discount": "FREE", "discountEndTime": "2026-01-01 08:00:00"}, NOW)[0] == "已过期"
    assert promo({"discount": "FREE", "discountEndTime": "?"}, NOW)[0] == "时间异常"
    s = {"discount": "_2X_FREE", "promotionRule": {"discount": "NORMAL"}}
    assert promo(s, NOW)[0] == "普通"
    s["mallSingleFree"] = {"status": "ONGOING", "endDate": "2026-01-03T12:00:00Z"}
    assert promo(s, NOW)[0] == "Free"
    assert env.rules.parsedate(1767225600000) == env.rules.parsedate(1767225600) == NOW


def test_filters_and_boundaries(env):
    r = env.rules
    cfg = r.Rule.parse(dict(low="1", high=2, hours=2, seeders=2))
    def reason(size=1, seeds=2, end="2026-01-01T02:00:00Z"):
        row = r.Sample("429", size*r.GIB, seeds, 0, "Free", r.parsedate(end))
        return row.reason(cfg, NOW)
    assert reason() == reason(2) == "匹配"
    assert reason(3) == "体积超限"
    assert reason(seeds=None) == "做种数不足或未知"
    assert reason(end=None) == "截止时间未知"
    assert reason(end="2026-01-01T01:59:59Z") == "剩余时间不足"
