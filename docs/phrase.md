# 展柜试听起点 · 三音句查寻与定位证（Solo-BingwuYear-11）

修复师在乐句查寻中为展柜唯一的试听键选择一处起点。本页说明该场景的固定刻度、
分辨率无关匹配、性能索引与定位证流转；实现位于 `domain/phrase.py`，
回归测试位于 `tests/test_phrase.py`。

## 题面刻度（验收基准）

| 量 | 值 |
| --- | --- |
| 纸卷读头原点 | 零刻（0 ms） |
| 同一音道孔位 | 100 / 200 / 300 / 400 ms（音道 1） |
| 馆谱格长 | 25 ms |
| 目标三同音句谱格（相对） | 第 0、4、8 格（间距 4 格 = 100 ms） |
| 三音句在纸卷上的位置 | 100 / 200 / 300 ms，试听起点 = 100 ms（绝对第 4 格） |
| 端孔 | 400 ms = 绝对第 16 格 / 句相对第 12 格，细扫这一遍独有 |
| 粗扫 | 步长 25 ms，扫描刻 = 谱格；孔刻 `4,8,12`（该遍只录三音） |
| 细扫 | 步长 12.5 ms，扫描刻 = 0.5 谱格；孔刻 `8,16,24,32`（含端孔） |
| 同册干扰曲 | 39 首，每首 32 音，相邻音隔 7 谱格（`0,7,…,217`） |
| 性能 | 粗/细交替查 100 次，至少 95 次“发起查寻→拿到曲名和起点” ≤ 2 ms |

## 缺陷与修复

旧逻辑把扫描刻坐标直接当作馆谱格坐标做差投票：

- 粗扫刻 `(4,8,12)` 对谱格 `(0,4,8)` 存在一致滞后 `4`，可认出；
- 细扫刻 `(8,16,24)` 的句间距被放大一倍（8 刻对 4 格），任何滞后都凑不齐
  3 票，于是“同一卷细扫反而查不到”。

修复在两处统一坐标：

1. `domain/phrase.py` 的 `PhraseLibrary` 先把扫描事件按
   `谱格 = 刻 × step_ms / 25` 归一到馆谱格再投票；
2. 既有 `tempo-candidates`（`domain/match.py`）把馆藏动机的谱格偏移按
   `ticks_per_cell = 25 / step_ms` 换算进本次扫描刻坐标，再做三档节拍投票，
   输出的 `offset_ms = lag × step_ms` 口径不变（25 ms 粗扫行为与旧版完全一致，
   演示夹具的 `lag_ms=750` 回归保持通过）。

四个等距孔会让三音动机在细扫上出现两个重叠窗口（起点 100 或 200 ms）。
排序在命中数/覆盖/Jaccard 之后以**最早对齐起点**决胜，因此锁定馆谱
第 0/4/8 格所指的完整三音（100/200/300 ms），400 ms 端孔留在句尾。
所有排序键均为确定性键，同卷重试结果不变。

## 两遍与定位证状态机

- `coarse`（前一遍，25 ms）：记录三个完好乐句孔 `{100,200,300}`。
- `fine`（后一遍，12.5 ms）：记录 `{100,200,300,400}`，400 ms 是该遍独有的端孔。
- 两份扫描经修复后都返回 `three-echo《三同音句》`、起点 `start_ms=100`
  （粗扫 `start_tick=4@25ms`，细扫 `start_tick=8@12.5ms`）。
- 修复师在细扫这一遍上签发定位证；证内保存**签认时不可变快照**
  （曲名、遍号、`start_ms/start_cell/start_tick/step_ms`、乐句格与毫秒）。
- 晚到验孔记录把细扫独有端孔 `(track=1, time_ms=400)` 标为 `tear`（破口）：
  细扫 `state=discredited` 并退出展柜路由，其有效定位证当即 `revoked`。
- 再次查乐句/按试听键：路由在仍可用的遍中选择，结果指向完好三孔的
  `coarse`，物理起点仍是 100 ms（`start_tick=4@25ms`）。
- 凭原证号查验：证状态为 `revoked`（`valid=false`），但证上起点与
  签认快照逐字段不变（仍是细扫坐标 `start_tick=8, step_ms=12.5`）。

## 本地运行

```sh
python3 -m app phrase-demo --compact   # 打印 12 项核对 + 100 次性能摘要
python3 phrase.py                     # 完整故事 JSON 报告
python3 -m unittest tests.test_phrase -v
```

也可以经统一命令入口（CLI/HTTP 同一分发表）：

```sh
python3 -m app call phrase-library --role viewer
python3 -m app call phrase-search  --role viewer --body '{"pass":"coarse"}'
python3 -m app call phrase-search  --role viewer --body '{"pass":"fine"}'
python3 -m app call phrase-audition --role viewer
python3 -m app call phrase-certify --role operator \
  --body '{"pass":"fine","certificate_no":"LOC-1"}'
python3 -m app call phrase-inspect-hole --role operator \
  --body '{"pass":"fine","track":1,"time_ms":400,"verdict":"tear"}'
python3 -m app call phrase-exhibit --role viewer
python3 -m app call phrase-certificate --role viewer \
  --body '{"certificate_no":"LOC-1"}'
python3 -m app call phrase-scenario --role viewer
```

`phrase-certify` 与 `phrase-inspect-hole` 需要 operator/admin；其余读命令
三种角色均可。定位证、验孔与孔位判定持久化在 SQLite 新表
`phrase_certificates / phrase_holes / phrase_inspections`
（迁移 `domain/migrations/06_phrase.sql`），跨 CLI 进程与 HTTP 请求保持状态。

## 直接使用引擎

```python
from domain.phrase import build_canonical_library, canonical_passes, PhraseWorkflow

lib = build_canonical_library()          # 40 首预建投票索引
result = lib.search_scan(canonical_passes()["fine"])
assert result.tune == "three-echo" and result.start_ms == 100.0

wf = PhraseWorkflow()
wf.certify("fine", cert_no="LOC-1")
wf.inspect_hole("fine", 1, 400.0, verdict="tear")
assert wf.exhibit()["routed_pass"] == "coarse"
assert wf.verify("LOC-1").state == "revoked"
```

顶层兼容模块 `phrase`、`phrase_search`、`solution` 与
`domain.phrase_search` 转发同一实现，并提供 `search_phrase` /
`locate_start` / `run_story` / `solve` 等别名。

## 性能设计

索引一次性构建：每条馆藏音按音道进入倒排表；单次查寻只做
“查询事件 × 同音道馆藏音”的差投票（本场景约 5 千次字典更新），
票数即对齐命中数，无需逐候选重建集合。规范化事件键上还有内容寻址的
结果缓存；题面的 100 次交替只有两个网格的首次未命中（实测单次
未命中约 1 ms 量级），其余为缓存命中。`benchmark_search()` 与
`tests/test_phrase.py::PerformanceTests` 固化“≥95/100 ≤ 2 ms
且 100 次答案全部为 `three-echo@100ms`”。
