"""独立模拟 MoviePilot V3、馒头和两个下载器，不发任何网络请求。"""
import ast
import copy
import importlib
import json
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType, SimpleNamespace as Obj
from unittest.mock import MagicMock

import pytest
from torrentool.api import Torrent

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "plugins.v3/mteamflow"
DATA = b"d4:infod6:lengthi3e4:name4:test12:piece lengthi16384e6:pieces20:01234567890123456789ee"
BTIH = Torrent.from_string(DATA).info_hash
ALLOWED = f"121:{BTIH}"


@pytest.fixture()
def runtime(monkeypatch):
    """仅替换 MP 模块，其余依赖、表单模型、定时器和种子解析使用真实库。"""
    def stub(name):
        if name in modules:
            return modules[name]
        obj = ModuleType(name)
        obj.__path__ = [str(SOURCE.parent)] if name == "app.plugins" else []
        modules[name] = obj
        monkeypatch.setitem(sys.modules, name, obj)
        if "." in name:
            parent, part = name.rsplit(".", 1)
            setattr(stub(parent), part, obj)
        return obj

    modules = {}
    for path in SOURCE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_bytes())):
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "app":
                for entry in node.names:
                    module = stub(node.module)
                    if not hasattr(module, entry.name):
                        setattr(module, entry.name, MagicMock())
    stub("app.plugins")._PluginBase = object
    stub("app.sdk.events").eventmanager.register = lambda _: lambda f: f
    stub("app.sdk.config").settings = Obj(TZ="Asia/Shanghai", PROXY=None)
    stub("app.schemas").Response = Obj
    stub("app.schemas").TorrentInfo = lambda **kw: Obj(date_elapsed=None, freedate_diff=None, site_cookie=None, **kw)
    stub("app.modules.indexer.spider.mtorrent").MTorrentSpider = lambda site: Obj(
        get_download_url=lambda key: "[dummy]https://api.m-team.cc/api/torrent/genDlToken")
    stub("app.sdk.network").SitesHelper.return_value.get_indexers.return_value = [
        {"id": 7, "name": "测试", "domain": "https://kp.m-team.cc/"},
        {"id": 8, "name": "伪站", "domain": "https://m-team.cc.example.net/"}]
    name = "app.plugins.mteamflow"
    previous = {k: sys.modules.pop(k) for k in list(sys.modules)
                if k == name or k.startswith(name + ".")}
    try:
        m = importlib.import_module(name)
        site = Obj(id=7, name="测试", domain="m-team.cc", public=False)
        m.SiteOper.return_value.get.return_value = site
        dl = MagicMock()
        dl.is_inactive.return_value = False
        dl.get_torrents.return_value = ([], False)
        dl.add_torrent.return_value = (True, "")
        dl.get_torrent_id_by_tag.return_value = BTIH
        dl.get_downloading_torrents.return_value = []
        service = Obj(instance=dl, name="qb")
        helper = m.DownloaderHelper.return_value
        helper.get_configs.return_value = {"qb": service}
        helper.get_service.return_value = service
        helper.is_downloader.side_effect = lambda n, **kw: n == "qbittorrent"
        app = m.MTeamFlow()
        db = {}
        app.get_data = lambda k, *a: copy.deepcopy(db.get(k))
        app.save_data = lambda k, v: db.update({k: copy.deepcopy(v)})
        app.del_data = lambda k: db.pop(k, None)
        app.post_message = app.update_config = MagicMock()
        app.eventmanager = MagicMock()
        app.systemmessage = MagicMock()
        app.chain = MagicMock()
        app.chain.run_module.return_value = []
        m.schemas.DownloaderInfo = lambda: Obj(upload_speed=0, download_speed=0)
        monkeypatch.setattr(m.time, "sleep", lambda _: None)
        app.init_plugin({"enabled": True, "tasks": [dict(
            id="abc123", name="测试", site_id=7, downloader="qb", enabled=True,
            save_path="/test", notify=False, authorization=ALLOWED, except_subscribe=False)]})
        task = app._task_configs["abc123"]
        app._MTeamFlow__get_redict_url = MagicMock(return_value="https://api.m-team.cc/data")
        app._MTeamFlow__download_indirect_content = MagicMock(return_value=DATA)
        scope = sys.modules[name + ".scope"]
        scope.fetch = MagicMock(return_value=[dict(id=121, category=429, size=3, name="fixture",
                                                   status={"discount": "FREE", "hr": False})])
        with app._task_scope(task.id):
            yield Obj(app=app, m=m, task=task, db=db, dl=dl, scope=scope, site=site, helper=helper)
    finally:
        for k in list(sys.modules):
            if k == name or k.startswith(name + "."):
                sys.modules.pop(k)
        sys.modules.update(previous)


def candidate(rt):
    return rt.scope.candidates(rt.task, None, {"reason_counts": Counter()})[0]


def test_default_off_and_contract(runtime):
    rt = runtime
    assert rt.task.enabled and rt.task.brush_tag.startswith("MTF429-")
    assert len(rt.app.get_service()) == 2
    assert rt.app.get_render_mode() == ("vue", "dist/assets")
    assert all(r["auth"] == "bear" for r in rt.app.get_api())
    assert not rt.m.BrushTaskPayload(name="test", site_id=7, downloader="qb").enabled
    rt.app.init_plugin({})
    assert not rt.app.get_state() and not rt.app.get_service()


def test_roundtrip_and_schedule(runtime):
    rt = runtime
    rt.task.cron = "5 1 * * *"
    rt.task.check_interval = 17
    assert rt.m.BrushTaskConfig(rt.task.to_dict()).approved == {"121": BTIH}
    assert rt.app.get_service()[1]["kwargs"]["minutes"] == 17
    assert rt.app.get_service()[0]["trigger"].__class__.__name__ == "CronTrigger"
    rt.task.enabled = False
    assert not rt.app.get_service()


@pytest.mark.parametrize("value", ["*", "1:abc", "https://example.org", ALLOWED + "\n" + ALLOWED,
                                   "121:" + "x"*40, "121:" + "F"*40 + "\n122:" + "f"*40])
def test_invalid_grants(runtime, value):
    with pytest.raises(ValueError):
        runtime.m.BrushTaskPayload(name="test", site_id=7, downloader="qb", authorization=value)


def test_invalid_sites_and_tags(runtime):
    assert set(runtime.scope.sites()) == {"7"}
    assert not runtime.scope.valid_url("https://m-team.cc.evil.org/")
    assert not runtime.scope.valid_url("http://m-team.cc/")
    assert runtime.scope.page_id("https://kp.m-team.cc/detail/121?test=1") == "121"
    assert runtime.scope.page_id("https://example.org/detail/121") == ""
    assert runtime.task.brush_tag != runtime.m.BrushTaskConfig({"id": "other"}).brush_tag


def test_candidates(runtime):
    rows = [{"id": 121, "category": 430}, {"id": 555, "category": 429}, {"id": 121, "category": "429"}]
    assert list(runtime.scope.allowed_rows(runtime.task, rows)) == [("121", rows[-1])]
    assert not list(runtime.scope.allowed_rows(runtime.task, rows, set()))
    assert len(list(runtime.scope.allowed_rows(runtime.task, rows, {"121"}))) == 1
    row = runtime.scope.fetch.return_value[0]
    row["status"].pop("hr")
    assert not runtime.scope.candidates(runtime.task, None, {"reason_counts": Counter()})
    runtime.task.non_hr_label = "verified"
    row["labelsNew"] = ["verified"]
    assert candidate(runtime).category == "429"
    row["status"]["hr"] = True
    assert not runtime.scope.candidates(runtime.task, None, {"reason_counts": Counter()})


def test_qb_add_and_duplicate_guard(runtime):
    rt = runtime
    torrent = candidate(rt)
    assert rt.app._MTeamFlow__download(torrent) == BTIH
    assert rt.dl.add_torrent.call_args.kwargs["tag"][0] == rt.task.brush_tag
    rt.dl.get_torrents.return_value = ([{"hash": BTIH}], False)
    assert not rt.app._MTeamFlow__download(torrent)
    assert rt.dl.add_torrent.call_count == 1


def test_transmission(runtime):
    rt = runtime
    rt.helper.is_downloader.side_effect = lambda n, **kw: n == "transmission"
    rt.dl.add_torrent.return_value = Obj(hashString=BTIH)
    assert rt.app._MTeamFlow__download(candidate(rt)) == BTIH
    assert rt.dl.add_torrent.call_args.kwargs["labels"] == [rt.task.brush_tag]


@pytest.mark.parametrize("case", ["id", "hash", "size", "pause", "host", "catalog"])
def test_rejects_unowned_or_changed_download(runtime, case):
    rt = runtime
    item = candidate(rt)
    if case == "id":
        item.page_url = "https://kp.m-team.cc/detail/122"
    elif case == "hash":
        rt.task.approved["121"] = "e"*40
    elif case == "size":
        item.size = 99
    elif case == "pause":
        rt.task.enabled = False
    elif case == "host":
        rt.app._MTeamFlow__get_redict_url.return_value = "https://example.com/x"
    else:
        rt.dl.get_torrents.return_value = ([], True)
    assert not rt.app._MTeamFlow__download(item)
    rt.dl.add_torrent.assert_not_called()


def test_cleanup_boundaries(runtime):
    rt = runtime
    item = candidate(rt)
    rt.app._save_task_data(rt.task.id, "torrents", {BTIH: {"page_url": item.page_url, "owner_hash": BTIH, "task_id": rt.task.id, "hit_and_run": False}})
    row = {"hash": BTIH, "tags": rt.task.brush_tag}
    rt.dl.get_torrents.return_value = ([row], False)
    check = lambda: rt.app._confirm_cleanup(rt.task, rt.dl, [BTIH])
    assert not check()
    rt.task.allow_cleanup = True
    assert check() == [BTIH]
    for value in ("", "刷流-馒头", rt.task.brush_tag + ",保留", rt.task.brush_tag + ",x"):
        row["tags"] = value
        assert not check()
    row["tags"] = rt.task.brush_tag
    rt.task.strict_admission = True
    assert not check()
    rt.task.strict_admission = False
    rt.task.approved = {"121": "e"*40}
    assert not check()


def test_brush_roundtrip(runtime):
    rt = runtime
    report = rt.app._new_run_report("brush")
    rt.app._run_brush(rt.task, report)
    assert report["added_count"] == 1, report
    assert BTIH in rt.app._get_task_data(rt.task.id, "torrents")
    assert "dummy" not in json.dumps(rt.db)
    rt.app._run_brush(rt.task, rt.app._new_run_report("brush"))
    assert rt.dl.add_torrent.call_count == 1


def test_automatic_429_excludes_siblings(runtime):
    rt = runtime
    rt.task.approved = {}
    rt.scope.fetch.return_value.extend([{"id": 123, "category": "430"}, {"id": 124}])
    report = rt.app._new_run_report("brush")
    rt.app._run_brush(rt.task, report)
    assert (report["source_count"], report["added_count"]) == (3, 1)
    assert rt.app._get_task_data(rt.task.id, "torrents")[BTIH]["owner_hash"] == BTIH
    assert rt.dl.add_torrent.call_count == 1


@pytest.mark.parametrize("scenario", ["success", "fail", "disabled", "hr", "unknown", "other_tag", "dynamic", "global"])
def test_check_and_delete(runtime, scenario):
    rt = runtime
    rt.app._run_brush(rt.task, rt.app._new_run_report("brush"))
    rt.task.allow_cleanup = scenario != "disabled"
    rt.task.seed_time = 48
    rt.task.notify = True
    rt.app._MTeamFlow__send_delete_message = MagicMock()
    then = int(rt.m.time.time()) - 72 * 3600
    row = dict(hash=BTIH, name="fixture", tags=rt.task.brush_tag, added_on=then, completion_on=then,
               total_size=3, progress=1.0, downloaded=3, seeding_time=72*3600, state="uploading")
    if scenario == "other_tag":
        row["tags"] += ",MOVIEPILOT"
    if scenario in ("dynamic", "global"):
        rt.task.proxy_delete = True
        rt.task.delete_size_range = "300-400"
        row["total_size"] = 401 * 1024**3
        records = rt.app._get_task_data(rt.task.id, "torrents")
        records[BTIH]["size"] = row["total_size"]
        rt.app._save_task_data(rt.task.id, "torrents", records)
        rt.dl.get_completed_torrents.return_value = [row]
    if scenario in ("hr", "unknown"):
        records = rt.app._get_task_data(rt.task.id, "torrents")
        records[BTIH]["hit_and_run"] = True if scenario == "hr" else None
        rt.app._save_task_data(rt.task.id, "torrents", records)
    rt.dl.get_torrents.return_value = ([row], False)
    rt.dl.delete_torrents.return_value = scenario != "fail"
    report = rt.app._new_run_report("check")
    if scenario == "global":
        rt.app._global_proxy_delete = True
        rt.app._global_delete_size_range = "300-400"
        assert rt.app._run_global_dynamic_delete() == 1
        rt.dl.delete_torrents.assert_called_once_with(ids=[BTIH], delete_file=True)
        return
    rt.app._run_check(rt.task, report)
    if scenario in ("success", "fail", "dynamic"):
        rt.dl.delete_torrents.assert_called_once_with(ids=[BTIH], delete_file=True)
    else:
        rt.dl.delete_torrents.assert_not_called()
    assert report["deleted_count"] == int(scenario in ("success", "dynamic"))
    assert rt.app._MTeamFlow__send_delete_message.call_count == report["deleted_count"]
    assert "_plan_reason" not in str(rt.db)


@pytest.mark.parametrize("mode", ["ok", "redirect", "badbody", "host", "failcode"])
def test_exchange_and_torrent_validation(runtime, mode):
    rt = runtime
    del rt.app._MTeamFlow__get_redict_url
    del rt.app._MTeamFlow__download_indirect_content
    item = candidate(rt)
    ticket = dict(method="post", params={"id": "121"}, header={"x-api-key": "fixture-only"}, result="data")
    prefix = rt.m.base64.b64encode(json.dumps(ticket).encode()).decode()
    item.enclosure = f"[{prefix}]https://api.m-team.cc/api/torrent/genDlToken"
    request = rt.m.RequestUtils.return_value
    result = dict(code="1" if mode == "failcode" else "0",
                  data="https://test.invalid/" if mode == "host" else "https://api.m-team.cc/data")
    request.post_res.return_value = Obj(status_code=200, json=lambda: result)
    request.get_res.return_value = Obj(status_code=302 if mode == "redirect" else 200,
                                        content=b"<html>" if mode == "badbody" else DATA)
    assert rt.app._MTeamFlow__download(item) == (BTIH if mode == "ok" else None)
    assert request.post_res.call_args.kwargs["allow_redirects"] is False
    if mode in ("host", "failcode"):
        request.get_res.assert_not_called()
    if mode == "badbody":
        assert not rt.app._MTeamFlow__download(item)
        assert request.post_res.call_count == 1
    assert "fixture-only" not in str(rt.db) and prefix not in str(rt.db)


@pytest.mark.parametrize("plugin_on,task_on", [(True, True), (True, False), (False, True), (False, False)])
def test_summary_matches_scheduler(runtime, plugin_on, task_on):
    rt = runtime
    rt.app._enabled = plugin_on
    rt.task.enabled = task_on
    row = rt.app.get_status().data["tasks"][0]
    assert bool(row["next_run_at"]) == bool(rt.app.get_service()) == (plugin_on and task_on)
    if not (plugin_on and task_on):
        assert not rt.app.run_task(rt.task.id).success
        assert not rt.app.check_task(rt.task.id).success
        rt.scope.fetch.assert_not_called()


def test_no_clear_while_managing(runtime):
    rt = runtime
    rt.app._run_brush(rt.task, rt.app._new_run_report("brush"))
    before = copy.deepcopy(rt.db)
    assert not rt.app.clear_task_data(rt.task.id).success
    assert rt.db == before
    assert BTIH in rt.app._get_task_data(rt.task.id, "torrents")
    rt.dl.delete_torrents.assert_not_called()


@pytest.mark.parametrize("tag", ["刷流", "MTF429", "own", "multi"])
def test_no_takeover_by_label_alone(runtime, tag):
    rt = runtime
    rt.task.allow_cleanup = True
    rt.task.seed_time = 1
    labels = {"own": rt.task.brush_tag, "multi": rt.task.brush_tag + ",刷流"}.get(tag, tag)
    rt.dl.get_torrents.return_value = ([dict(hash=BTIH, tags=labels, total_size=3,
                                             progress=1.0, completion_on=1)], False)
    rt.app._run_check(rt.task, rt.app._new_run_report("check"))
    rt.dl.delete_torrents.assert_not_called()
    assert not rt.app._get_task_data(rt.task.id, "torrents")


def test_50_unmarked_refresh_and_history(runtime):
    rt = runtime
    rt.task.approved = {}
    rt.scope.fetch.return_value = [
        dict(id=i+1, category=429, size=3, name=str(i), status={"discount":"FREE"}) for i in range(50)]
    report = rt.app._new_run_report("brush")
    rt.app._run_brush(rt.task, report)
    assert report["result"] == "no_candidates"
    assert report["source_count"] == report["prefiltered_count"] == report["filtered_count"] == 50
    assert report["reason_counts"] == {"站点未标注 H&R":50}
    assert report["hr_counts"] == {"unmarked":50}
    assert report["unmarked_preview"] == {"count": 50, "matched": 50, "reasons": {}}
    assert report["attempted_count"] == report["added_count"] == 0
    rt.dl.add_torrent.assert_not_called()
    old = dict(kind="brush", success=True, source_count=50, candidate_count=0, filtered_count=0,
               reason_counts={"考核未确认或存在 H&R":50}, added_count=0)
    rt.app._save_task_data(rt.task.id, "runs", [old])
    view = rt.app._build_task_detail(rt.task.id)
    assert view["runs"][0]["filtered_count"] == view["summary"]["last_run"]["filtered_count"] == 50
    assert view["runs"][0]["legacy_counts"]
    assert rt.app._get_task_data(rt.task.id, "runs")[0] == old


@pytest.mark.parametrize("row, status, state", [
    ({}, {"isHr": "YES"}, "required"),
    ({"labelsNew": ["免H&R"]}, {"hitAndRun": 1}, "required"),
    ({"labelsNew": ["免考核", "H&R"]}, {"hr": 0}, "required"),
    ({"labelsNew": [{"name":"HnR"}]}, {}, "required"),
    ({"labelsNew": ["非完整免考核标签"]}, {}, "unmarked"),
    ({"hr": None}, {}, "invalid"),
    ({"isHnR": "unknown"}, {"hr":False}, "invalid"),
    ({"labelsNew": [{"name":"免考核"}]}, {}, "exempt"),
    ({"labels": ["NO H&R"]}, {}, "exempt"),
    ({"isHitAndRun": "0"}, {}, "exempt"),
    ({"hr_exempt": True}, {}, "exempt"),
    ({"hit_and_run": False}, {"isHR": True}, "required"),
    ({"name":"免考核"}, {}, "unmarked"),
])
def test_assessment_fields(runtime, row, status, state):
    duty, actual, _ = runtime.scope.assessment(row, status, runtime.task)
    assert actual == state
    assert duty is {"required":True, "exempt":False}.get(state)


def test_allow_unmarked_protects_download(runtime):
    rt = runtime
    rt.task.allow_unmarked = rt.task.allow_cleanup = True
    assert rt.m.BrushTaskConfig(rt.task.to_dict()).allow_unmarked
    assert not rt.m.BrushTaskPayload(name="x", downloader="qb", site_id=7).allow_unmarked
    rt.scope.fetch.return_value[0]["status"].pop("hr")
    report = rt.app._new_run_report("brush")
    rt.app._run_brush(rt.task, report)
    assert report["attempted_count"] == report["added_count"] == 1
    record = rt.app._get_task_data(rt.task.id, "torrents")[BTIH]
    assert record["unknown_duty"] and record["hit_and_run"] is None
    rt.dl.get_torrents.return_value = ([dict(hash=BTIH, tags=rt.task.brush_tag)],False)
    assert not rt.app._confirm_cleanup(rt.task,rt.dl,[BTIH])
    rt.task.seed_ratio = 0.1
    assert not rt.app._MTeamFlow__evaluate_conditions_for_delete({"ratio":99,"progress":1},record)[0]
    rt.dl.delete_torrents.assert_not_called()


@pytest.mark.parametrize("block", ["site","positive","invalid","strict","nonfree","large","other"])
def test_allow_unmarked_still_blocks(runtime, block):
    rt = runtime
    rt.task.allow_unmarked = True
    row = rt.scope.fetch.return_value[0]
    row["status"].pop("hr")
    if block == "site":
        rt.task.site_hr_active = True
    elif block == "positive":
        row["labelsNew"] = ["H&R"]
    elif block == "invalid":
        row["status"]["hr"] = "?"
    elif block == "strict":
        rt.task.strict_admission = True
        assert not rt.scope.candidates(rt.task, None, {"reason_counts":Counter()})
        return
    elif block == "nonfree":
        row["status"]["discount"] = "NORMAL"
    elif block == "large":
        row["size"] = 51*1024**3
        rt.task.size = "2-50"
    elif block == "other":
        row["category"] = "430"
    report = rt.app._new_run_report("brush")
    rt.app._run_brush(rt.task, report)
    assert report["filtered_count"] == 1 and not report["attempted_count"]
    rt.dl.add_torrent.assert_not_called()


def test_mixed_accounting(runtime):
    rt = runtime
    rt.task.approved = {}
    rt.task.except_subscribe = True
    rt.app._MTeamFlow__get_subscribe_titles = lambda: {"sub"}
    rt.app._MTeamFlow__filter_torrents_contains_subscribe = lambda rows,titles: [x for x in rows if x.title not in titles]
    rt.scope.fetch.return_value = [
        dict(id=i+1, category=429, size=3, name=name, status=status)
        for i,(name,status) in enumerate([
            ("absent",{"discount":"FREE"}),("hr",{"discount":"FREE","hr":True}),
            ("sub",{"discount":"FREE","hr":False}),("normal",{"discount":"NORMAL","hr":False}),
            ("ok",{"discount":"FREE","hr":False}),("duplicate",{"discount":"FREE","hr":False})])]
    report = rt.app._new_run_report("brush")
    rt.app._run_brush(rt.task, report)
    assert report["prefiltered_count"] == 2 and report["subscription_excluded"] == 1
    assert report["filtered_count"] == 4 and report["added_count"] == 1
    assert rt.dl.add_torrent.call_count == 1
    assert report["failed_count"] == 1 and report["attempted_count"] == 2
    assert sum(report["reason_counts"].values()) == report["source_count"]-report["added_count"] == 5


def test_preview_is_local(runtime, monkeypatch):
    rt = runtime
    rt.task.approved = {}
    rt.task.size = "1-5"
    rt.task.seeder = "10"
    rt.task.except_subscribe = True
    rt.app._MTeamFlow__get_subscribe_titles = lambda: {"blocked"}
    rt.scope.fetch.return_value = [
        dict(id=i+1, category=429, size=size*1024**3, name=name,
             status={"discount":discount, "seeders":seeds})
        for i,(size,name,discount,seeds) in enumerate([
            (2,"a","FREE",1), (2,"blocked","NORMAL",1), (8,"c","NORMAL",1),
            (8,"d","FREE",1), (2,"e","FREE",20), (0,"f","FREE",0)])]
    url = MagicMock()
    monkeypatch.setattr(sys.modules["app.modules.indexer.spider.mtorrent"], "MTorrentSpider",
                        lambda site: Obj(get_download_url=url))
    report = rt.app._new_run_report("brush")
    rt.app._run_brush(rt.task, report)
    assert report["unmarked_preview"] == {"count": 6, "matched": 1, "reasons": {
        "命中订阅内容":1, "非免费种子":1, "种子大小不在范围内":1, "做种人数超过上限":1, "体积或人数异常":1}}
    assert report["reason_counts"] == {"站点未标注 H&R":6}
    assert report["filtered_count"] == 6 and report["candidate_count"] == 0
    rt.scope.fetch.assert_called_once()
    url.assert_not_called()
    rt.dl.add_torrent.assert_not_called()


@pytest.mark.parametrize("limit", ["none", "task", "global", "strict"])
def test_sample_only_when_required(runtime, limit):
    rt = runtime
    measure = rt.app._MTeamFlow__get_average_bandwidth = MagicMock(return_value=(5000, 5000))
    if limit == "task":
        rt.task.maxupspeed = 1
    if limit == "global":
        rt.app._global_maxdlspeed = 1
    if limit == "strict":
        rt.task.strict_admission = True
        measure.return_value = (None, None)
        rt.app._strict_preconditions = MagicMock(return_value=None)
    passed, reason = rt.app._MTeamFlow__evaluate_pre_conditions_for_brush()
    assert measure.call_count == int(limit != "none")
    assert passed == (limit == "none"), reason


def test_manual_and_scheduled_coalescing(runtime):
    rt = runtime
    app, tid = rt.app, rt.task.id
    rt.scope.fetch.return_value = []
    rt.m.ThreadHelper.return_value.submit.side_effect = lambda func, key: func(key)
    assert app._submit_task_operation(tid, "brush").success
    app.check(tid, wait_for_lock=True)
    app.brush(tid)
    assert not app._submit_task_operation(tid, "brush").success
    runs = app._get_task_data(tid, "runs")
    assert [r["origin"] for r in runs] == ["到期", "手动"]
    assert rt.scope.fetch.call_count == 1
    runs[-1]["fetch_at"] -= 56
    app._save_task_data(tid, "runs", runs)
    app.brush(tid)
    assert rt.scope.fetch.call_count == 2
    assert app._get_task_data(tid, "runs")[0]["origin"] == "定时"
    assert not app._is_task_busy(tid)


@pytest.mark.parametrize("first", ["brush", "check"])
def test_simultaneous_jobs(runtime, first):
    from threading import Event
    from concurrent.futures import ThreadPoolExecutor
    app, tid = runtime.app, runtime.task.id
    second = "check" if first == "brush" else "brush"
    entered, waiting, release = Event(), Event(), Event()
    def hold(task, report):
        entered.set()
        assert release.wait(5)
    def other():
        waiting.set()
        getattr(app, second)(tid)
    setattr(app, "_run_" + first, hold)
    setattr(app, "_run_" + second, MagicMock())
    with ThreadPoolExecutor(max_workers=2) as pool:
        one = pool.submit(getattr(app, first), tid)
        assert entered.wait(3)
        two = pool.submit(other)
        assert waiting.wait(3)
        release.set()
        one.result(5)
        two.result(5)
    assert [r["kind"] for r in app._get_task_data(tid, "runs")] == [second, first]
    assert not app._is_task_busy(tid)


def test_failed_write_releases_locks(runtime):
    app, tid = runtime.app, runtime.task.id
    app._append_run = MagicMock(side_effect=ValueError("storage"))
    with pytest.raises(ValueError, match="storage"):
        app.check(tid)
    assert not app._is_task_busy(tid) and not app._operation_locks[tid].locked()
