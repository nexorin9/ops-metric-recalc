# 金标准夹具

本目录存放**人工标注**的判定夹具（不少于 60 例，负样本占比不低于 50%），参与通过判定。

规则：

- 严禁由规则生成器自产样例充当金标准（生成器按规则造数，规则当然全过，属自证循环）；
- 生成器造的压力集只放 `tests/stress/`，只用于鲁棒性与压力验证，**不得**用于声明准确率；
- 冻结后只允许新增 case，不得修改既有 `expected_*` 期望值（冻结校验由 task 54 落地）。

每条夹具字段：`case_id / meeting_id / audio_span_ms / expected_spoken_metric / expected_caliber_code /
expected_attribution / expected_reject_reason / basis_quote / annotator / annotated_at`。

填充任务：task 5（金标准夹具采集与冻结校验脚本）。
