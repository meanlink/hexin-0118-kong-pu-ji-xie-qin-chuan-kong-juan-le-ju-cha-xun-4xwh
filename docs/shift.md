# 孔谱 · 机械琴穿孔卷乐句查寻值班交接

上游提供机械钢琴纸卷扫描区间与馆藏曲目的孔道位置，下游采用保留偏移、节拍比例与当前曲谱版本的区段对照记录。

重设读头、标记撕裂假孔或撤版后，旧定位不再作为准确对照。在线计算依据为通道同位投票、三档节拍伸缩及 Jaccard 穿孔匹配。

## 模块和业务规则

- 机械琴卷仓标。实物卷的纸幅、打孔道数与构成记录支持物理纸幅检索；脆弱卷可禁止建立新扫描。
- 采集手轮和走向。扫描记录步长与反向卷走法；更改读头步长时，旧推荐段自动失效。
- 切段穿孔和局部屏蔽。每段切取范围内保存稀疏穿孔；边缘遮挡标注将掩去撕裂误读的孔位。
- 对照曲目与节拍样本。馆藏曲目存少量相对位置的对照穿孔；添加或替换人工谱例进位曲目版本。
- 节拍定位签证。通过少量走带比例、孔道投票与位置误差定位候选，鉴定收据保留试样版和对照曲版。

## 使用演示记录走完整班次

1. `tempo-candidates`（viewer）提交 `{"segment": "cuts3", "collection": "harps"}`。响应状态 200，核对 `{"reason": "matched"}`。
2. `bind-match`（admin）提交 `{"match_key": "proof0", "segment": "cuts3", "tune": "ben-12", "segment_revision": 4, "tune_revision": 4}`。响应状态 200，核对 `{"segment_revision": 4}`。
3. `match-record`（viewer）提交 `{"match_key": "proof0"}`。响应状态 200，核对 `{"lag_ms": 750}`。
4. `recalibrate-reader`（operator）提交 `{"scan": "sessionB", "revision": 1, "step_ms": 26}`。响应状态 200，核对 `{"revision": 2}`。
5. `tempo-candidates`（viewer）提交 `{"segment": "cuts3", "collection": "harps"}`。响应状态 200，核对 `{"reason": "rescan_required"}`。
6. `bind-match`（admin）提交 `{"match_key": "reprise", "segment": "cuts3", "tune": "ben-12", "segment_revision": 4, "tune_revision": 4}`。响应状态 409，核对 `{"error": "motif_unverified"}`。
