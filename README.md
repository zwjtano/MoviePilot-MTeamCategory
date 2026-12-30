# 馒头分类助手

MoviePilot V3 的只读插件。用站点返回的原始分类 ID 检查一页数据，回答三个问题。

- 这个分区实际返回了哪些分类，哪些记录没有 ID？
- 免费、双倍免费各有多少条，距离促销截止还有多久？
- 指定分类、体积、做种人数和剩余时长后，有多少条符合条件，其他记录为什么被排除？

[下载发行包](https://github.com/zwjtano/MoviePilot-MTeamCategory/releases/latest) · [插件设置与数据说明](plugins.v3/mteamcategory/README.md)

## 添加到 MoviePilot

适用于 MoviePilot **V3.3.10 或以上的 V3 主机**。运行时只依赖标准库与 MoviePilot SDK。

1. 在插件市场的仓库设置中**追加**下面的地址，保留已有仓库。
2. 刷新插件市场，搜索「馒头分类助手」并安装。
3. 打开设置，打开「启用助手」，保留「使用模拟数据」，保存后查看详情。

```text
https://github.com/zwjtano/MoviePilot-MTeamCategory
```

### 第一次验证

模拟数据完全离线。首先应看到 **6 条样本、5 条免费、1 条缺少分类**。填入分类 ID `9001` 和最低剩余促销小时 `6`，其余保持默认，保存后应有 **2 条匹配**。9001、9002 仅为虚构的测试编号。

真实预览时先清空示例 ID，关闭「使用模拟数据」，选择已在 MP 配置的站点和有权限的分区。保存并打开详情，先核对分布，再填写真实 ID 试算。没有账号数据时仍可运行模拟预览。

## 使用边界

灵感来自 [站点刷流](https://github.com/jxxghp/MoviePilot-Plugins/tree/main/plugins.v3/brushflow) 的选种条件和诊断思路。此插件独立运行，不依赖刷流插件，不修改其任务，不获取下载链接，不连接下载器，不自动下载、做种或删除文件。促销信息仅反映流量计费，不能说明分发授权。

详情页显示的是**首页至多 50 条记录的快照**。筛选在本地进行，无法用本页零匹配推断整个分区没有资源。实际分区权限、站点 API 返回和主机渲染需要在目标环境验证。

## 本地测试和打包

使用 Python 3.12 或更新版本，在单独的开发环境中运行以下命令。测试使用 SDK 替身和合成响应，不访问真实站点。

```shell
python -m pip install pytest
python -m pytest -q
python build.py
```

发布标签为 `MTeamCategory_v1.0.0`，资产为 `mteamcategory_v1.0.0.zip`，包根目录为 `mteamcategory/`。GitHub 自动生成的 Source code 压缩包是完整源码，不能代替插件资产。
