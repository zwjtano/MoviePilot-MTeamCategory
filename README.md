# MoviePilot 馒头 429 分区插件

把仓库地址追加到 MoviePilot V3 插件市场，刷新后按名称选择。两个插件分别安装，互不依赖。

```text
https://github.com/zwjtano/MoviePilot-MTeamCategory
```

## 馒头刷流工作台

[安装与使用说明](plugins.v3/mteamflow/README.md) · [下载工作台 1.0.4](https://github.com/zwjtano/MoviePilot-MTeamCategory/releases/tag/MTeamFlow_v1.0.4)

需要自动选种、下载器管理和动态清理时安装「馒头刷流工作台」。仅用于有权下载及分发的资源。插件、任务和自动清理默认关闭。仅使用此工作台创建的独立任务，不迁移或接管其他插件的下载。开启自动清理会连同文件一起删除，请先阅读使用说明。

工作台基于 [站点刷流 6.1.12](https://github.com/jxxghp/MoviePilot-Plugins/tree/dbdd4e1bf1ea5e5ddc99d0eb6afbaa45ab40efe5/plugins.v3/brushflow) 改编，采用 [GPLv3](plugins.v3/mteamflow/LICENSE)。

## 馒头分类助手

MoviePilot V3 只读插件。**v1.1.0 仅预览馒头高清无码区（429）**。查询时限定分区和分类 ID，收到结果后在去重和统计之前再次核对每条记录的原始 ID。未标分类、标清和其他分区均不展示。不会根据标题推测类别，也不会在没有匹配时扩大查询范围。

[下载发行包](https://github.com/zwjtano/MoviePilot-MTeamCategory/releases/tag/MTeamCategory_v1.1.0) · [插件设置与数据说明](plugins.v3/mteamcategory/README.md)

适用于 MoviePilot V3.3.10 或以上的 V3 主机。安装「馒头分类助手」，打开「启用助手」，保持「读取真实数据（429）」关闭，保存后查看详情。

### 第一次验证

默认离线模拟 4 条记录，包含 3 条免费，其中 1 条为双倍免费。将最低剩余促销小时设为 6，其他保持默认，保存后应有 **2 条匹配**。

查看真实数据时，选择已在 MP 配置且有相应访问权限的馒头站点，打开「读取真实数据（429）」，保存后查看详情。无需手填分类 ID。升级自 1.0.0 时，旧的分区和多分类配置失效，需重新开启真实预览。

### 分类助手使用边界

灵感来自 [站点刷流](https://github.com/jxxghp/MoviePilot-Plugins/tree/main/plugins.v3/brushflow) 的选种条件和诊断思路。此插件独立运行，不依赖刷流插件，不修改其任务，不获取下载链接，不连接下载器，不自动下载、做种或删除文件。促销信息仅反映流量计费，不能说明分发授权。

详情页显示的是**首页至多 50 条记录的快照**。筛选在本地进行，无法用本页零匹配推断整个分类没有资源。实际分区权限、站点 API 返回和主机渲染需要在目标环境验证。

## 本地测试和打包

使用 Python 3.12 或更新版本，在单独的开发环境中运行以下命令。测试使用 SDK 替身和合成响应，不访问真实站点。

```shell
python -m pip install pytest fastapi "pydantic>=2" "apscheduler<4" torrentool tzdata
python -m pytest -q
python build.py
```

分类助手的发布标签为 `MTeamCategory_v1.1.0`，资产为 `mteamcategory_v1.1.0.zip`，包根目录为 `mteamcategory/`。GitHub 自动生成的 Source code 压缩包是完整源码，不能代替插件资产。
