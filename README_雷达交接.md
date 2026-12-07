# 星布谷地 生物雷达 — 交接文档

## 目标

不注入 DLL，外部只读内存，实时显示当前星球刷新的生物（中文名 + 稀有度 + 数量）。

## 启动方式

| 文件 | 用途 |
|---|---|
| `radar.bat` | **正常使用**。自动提权（UAC 弹窗），失败则退回普通权限 |
| `radar_noelevate.bat` | 不提权直接跑（调试用） |
| `radar_preview.bat` | 假数据预览 UI（不开游戏，调界面用） |

程序内部也做自提升：非管理员时自动 `ShellExecuteW runas` 重启自己（`--no-elevate` 可禁用）。

## 功能清单

### 实时页
- 三张统计卡：在场生物 / 物种数 / 显示中
- 搜索（中文名/ID 实时过滤，ESC 清空）
- 稀有度胶囊筛选：全部 / 金 / 紫 / 白
- 区域下拉筛选：全地区 / 禾夏 / 塔法 / 星屿特产…
- 列表按稀有度→数量排序，变化时标 `+N` / `-N`
- 左侧稀有度色条

### 历史页
- 时间线：时间 + ＋/－ + 名称 + 稀有度 + 数量
- 按稀有度过滤
- 清空 / 导出 CSV
- 持久化到 `history.json`（上限 800 条）

### 设置页
- **外观**：深色 / 浅色 / 透明 + 不透明度滑块（45–100%）
- **显示**：仅实例（默认开）、显示 ID、显示地区、**只显示图鉴收录的物种（默认开）**
- **窗口**：关闭时最小化到托盘、管理员权限启动（默认开）、重置位置

### 其他
- 无边框圆角窗口，标题栏可拖动，位置记忆
- 置顶开关（标题栏 ◉，悬停显示提示）
- 托盘图标：显示窗口 / 退出
- 鼠标滚轮滚动（实时页 + 历史页）
- 稀有度配色按主题适配（浅色主题下「白」压深为 #475569，否则看不见）
- 历史记录导出 CSV

## 配置文件

`config.json`（exe 同级，自动生成）

```json
{
  "theme": "dark",        // dark / light / clear
  "alpha": 0.96,          // 0.35 ~ 1.0
  "show_id": false,
  "only_clone": true,
  "show_area": false,
  "alert_on": true,
  "alert_rank": "金",
  "alert_sound": true,
  "region": "全部",
  "tray": true,
  "click_through": false,
  "admin": true,
  "pos": [x, y]
}
```

## 数据文件

| 文件 | 内容 |
|---|---|
| `rarities.json` | 304 条 游戏ID → 白/紫/金 |
| `id2cn.json` | 304 条 游戏ID → 中文名 |
| `id2area.json` | 288 条 游戏ID → 出没地区 |
| `user_rarity.json` | **手工覆盖表，优先级最高**。键名用 ID 或中文名 |
| `config.json` | 用户设置 |
| `history.json` | 历史记录 |

优先级：`user_rarity.json` > `rarities.json` > 内置 `CATEGORY_IDS` > 拼音兜底

数据来源：`C:\Users\33219\Desktop\星布谷地图鉴汇总表.xlsx`（313 条，已匹配 304 条）

## 技术结论（已穷尽验证，不要重复试）

| 项 | 结论 |
|---|---|
| 引擎 | Unity 2022.3.43f1 + IL2CPP |
| 进程 | PetitPlanet.exe，全代码在 GameAssembly.dll |
| 加密 | mhypbase.dll 加密 metadata 与资源；global-metadata.dat 不常驻内存 |
| GameObject 名称 | 偏移 **+0x50** UTF-8 名称指针 |
| GameObject 激活 | 偏移 **+0x46** m_IsActive |
| Transform | +0x28 指向 Transform，但**读不到世界坐标** |
| 父节点 | +0x68 是自引用，场景层级读不到 |
| 世界坐标 | **读不到**。已排除 Transform 本体、TransformHierarchy、Renderer 组件数组、全内存页级 diff |

**因此无法实现「当前区域」精确隔离和屏幕 ESP**（除非注入或屏幕 CV）。
雷达统计的是进程里所有已加载且激活的生物本体；Unity 按需加载，实际接近可见范围。

## 关键实现

```python
NAME_OFF = 0x50      # GameObject 名称指针
ACTIVE_OFF = 0x46    # m_IsActive
```

扫描流程：
1. 从 UnityPlayer.dll 的 .rdata 提取 vtable 候选（指向 .text 的指针）
2. 全内存扫描这些 vtable → GameObject 实例列表
3. 名称命中率 ≥80% 且数量 >3000 识别正确的 vtable
4. 遍历读 +0x50 名称，过滤 `Cre_*` / `*_Cre_*`
5. 读 +0x46 只要激活的
6. **过滤部件/动作对象**（下面这个正则，否则数量虚高 3-4 倍）

```python
r'_(lod\d?|lodroot|body|normalwing|effwing|wing|shadowfin'
r'|chibang|dimian|mat|idle|holdshrimp\w*|codex\w*|gallery\w*'
r'|simplified|emission|normal|diffuse|mask'
r'|struggle|move\w*|reach\w*|stand\w*|attack\w*|swim\w*'
r'|wanxiangguan|climb\w*|fly\w*|eat\w*|sleep\w*'
r'|[bdnse]|[owmcs]_?[dms]?)\b'
```

名字解析支持三种格式：
- `Cre_2biobeach_mifeng_lod0(Clone)`
- `Cre_4insect_xuechong`（数字与类别不分开）
- `4insect_heifeng`（无 Cre_ 前缀）

## 已知问题

1. 200 个资产 ID 无中文名（图鉴只收 313 种，资产有 504 个生物 ID），显示原 ID + 兜底档位
2. 类别级 ID 无具体物种名：`smallshadow`（小鱼影）、`shufu`（鼠妇）等是容器名，一对多无法细分
3. 炫彩（Prismatic）无客户端标记，只能手工在 `user_rarity.json` 标
4. 区域筛选基于图鉴的「出没地区」，不是实时位置

## 数据再生成脚本

```
xlsx_to_rarity.py   → 从 Excel 生成 rarities.json / id2cn.json
xlsx_to_area.py     → 生成 id2area.json
patch_manual.py     → 补拼音不一致的 12 条
patch_final.py      → 补最后 5 条
```

## 打包（暂缓）

用户要求先加功能，打包待定。之前验证过：

- PyInstaller onedir 可运行（onefile 因临时目录权限失败）
- **windowed 模式必须处理 `sys.stdout is None`**，否则 print 崩溃（已在代码里重定向到 radar.log）

spec 参考（已删除，需要时重建）：

```python
datas=[('rarities.json','.'),('id2cn.json','.'),('id2area.json','.'),
       ('user_rarity.json','.')]
EXE(name='生物雷达', console=False, upx=True)
COLLECT(...)
```

## 历史脚本（可删）

`esp*.py`（坐标 ESP，失败）、`probe_*.py`（内存探测）、`ocr_*.py` / `extract_*.py`（早期 OCR，已被 Excel 取代）、`find_*.py`
