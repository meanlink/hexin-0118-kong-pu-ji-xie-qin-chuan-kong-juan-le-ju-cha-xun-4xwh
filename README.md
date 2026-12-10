# 孔谱 · 机械琴穿孔卷乐句查寻

机械钢琴纸卷扫描区间与馆藏曲目的孔道位置经在线校验后生成保留偏移、节拍比例与当前曲谱版本的区段对照记录。主要处理重设读头、标记撕裂假孔或撤版后，旧定位不再作为准确对照。

## 启动和演示

```sh
python3 -m app demo
python3 -m app phrase-demo --compact
python3 -m app seed
python3 -m app commands --role operator
python3 -m app call tempo-candidates --role viewer --body '{"segment":"cuts3","collection":"harps"}'
python3 -m unittest -q
```

`python3 -m app phrase-demo` 回放“三同音句粗/细扫查寻 → 定位证签发 →
端孔判破口后改路由到另一遍 → 原证失效但起点快照保留 → 100 次交替查寻
性能”的完整验收故事，详见 [展柜乐句查寻与定位证](docs/phrase.md)。

Docker 启动使用 `docker compose up -d --build --wait`。Gateway 监听 `http://127.0.0.1:19827`，可用 `GET /health` 探测。`SERVICE_PORT` 可覆盖端口，`SERVICE_DATABASE` 可覆盖本地 SQLite 路径。`./data/service.sqlite3` 为默认本地文件。结束时运行 `docker compose down`；仅需清除本地状态时追加 `-v`。

HTTP 先 `POST /session` 取得短期令牌，然后将 JSON 发送给 `POST /commands/<命令>`。角色和本地演示口令对应 `admin/admin-demo`、`operator/operator-demo`、`viewer/viewer-demo`。详细 HTTP 协议见 [接口说明](docs/http.md)，通用配置见 [.env.example](.env.example)。

## 业务操作

- 三角色均可用 `roll-record`、`housing-labels`、`paper-compatibility`、`roll-track-sizes`、`nearest-format`、`scan-record`、`scan-inventory`、`mirrored-scans`、`scan-lengths`、`scan-at-speed`、`segment-record`、`segment-inventory`、`scan-overlap`、`punch-activity`、`tune-record`、`collection-index`、`metrical-types`、`available-scores`、`motif-events`、`match-record`、`roll-certificates`、`tune-uses`、`timing-register`、`tempo-candidates`、`phrase-library`、`phrase-search`、`phrase-exhibit`、`phrase-audition`、`phrase-certificate`、`phrase-scenario`。
- 操作员和管理员可用 `fragile-rolls`、`restoration-material`、`register-spool`、`turning-readers`、`recalibrate-reader`、`trim-segment`、`staff-segments`、`revise-spool-segments`、`masked-holes`、`map-hole`、`retired-tunes`、`durations-by-tune`、`annotate-motif`、`low-confidence-issues`、`phrase-certify`、`phrase-inspect-hole`。
- 管理员专用 `shelve-roll`、`mark-fragile`、`rejected-scans`、`reject-spool`、`mask-tear`、`catalog-tune`、`retire-tune`、`bind-match`、`stale-certificates`。

[值班交接](docs/shift.md)列出工作流、业务规则和故障分支。实例数据放在 `fixtures/day.json`，业务处理位于 `domain/`，`runtime/` 提供本地 HTTP、授权、审计与 SQLite WAL，`tests/` 包含回归测试。展柜试听起点场景（粗/细网格归一、2ms 索引、定位证快照与验孔改路由）见 [docs/phrase.md](docs/phrase.md) 与 `tests/test_phrase.py`。

## 运行环境

使用 Python 3.11.2 标准库及 SQLite WAL。Compose 启动 API、Gateway、Worker、存储健康检查和审计五个服务，共用名为 `state` 的持久化卷。自带 `unittest` 测试套件，也可用环境已有的 `pytest -q` 执行。许可见 [MIT LICENSE](LICENSE)。
