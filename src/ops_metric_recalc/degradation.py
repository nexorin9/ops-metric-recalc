"""模型不可达降级：只出基线条目 + 顶部横幅 + 写回锁定。

ai_role=core 的硬要求：模型不可达时产品不能假装正常，也不能偷偷推进业务状态。

* 触发：网关连续失败达阈值（:data:`FAILURE_THRESHOLD`）即切降级；
* 持久：降级状态写进状态库并跨重启保持（:class:`DegradationState`）；
* 产出：只保留 ``origin = 规则基线`` 的条目，其余进「待人工抽取」队列并保留片段锚点；
* 锁定：降级期间写回与督办创建均被拒且**零网络调用**，不得产生口径版本变更与督办单；
* 不受影响：本地 ASR 照常转写与落盘。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

#: 连续失败阈值（连着这么多次失败即切降级）
FAILURE_THRESHOLD = 3

#: 基线来源标记（与 nlp/baseline.py 的 origin 对齐）
BASELINE_ORIGIN = "规则基线"

#: 顶部横幅文案模板（含条目数）
BANNER_TEMPLATE = (
    "语义抽取服务不可用，当前仅显示词典命中条目（{count} 条），写回已锁定"
)


class WritebackLockedError(RuntimeError):
    """降级模式下写回/督办被拒。"""


class DegradationState:
    """降级状态持久化（JSON 文件，跨重启保持；SQLite 由上层状态库镜像）。"""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else None
        self.active = False
        self.consecutive_failures = 0
        self.baseline_count = 0
        self._load()

    def _load(self) -> None:
        if self.path is None or not self.path.is_file():
            return
        import json

        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.active = bool(payload.get("active", False))
        self.consecutive_failures = int(payload.get("consecutive_failures", 0))
        self.baseline_count = int(payload.get("baseline_count", 0))

    def _persist(self) -> None:
        if self.path is None:
            return
        import json

        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(
                {
                    "active": self.active,
                    "consecutive_failures": self.consecutive_failures,
                    "baseline_count": self.baseline_count,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def record_failure(self) -> bool:
        """记一次失败；连续失败达阈值则切降级，返回本次是否刚触发。"""
        self.consecutive_failures += 1
        triggered = False
        if self.consecutive_failures >= FAILURE_THRESHOLD and not self.active:
            self.active = True
            triggered = True
        self._persist()
        return triggered

    def record_success(self) -> None:
        """一次成功重置连续失败计数；降级不自动解除（须显式 recover）。"""
        self.consecutive_failures = 0
        self._persist()

    def recover(self) -> None:
        """模型恢复后显式解除降级。"""
        self.active = False
        self.consecutive_failures = 0
        self._persist()

    def set_baseline_count(self, count: int) -> None:
        """记录本次降级产出的基线条目数并持久化（横幅据此显示数量）。"""
        self.baseline_count = int(count)
        self._persist()

    @property
    def banner_text(self) -> str:
        return BANNER_TEMPLATE.format(count=self.baseline_count)


@dataclass
class DegradedOutput:
    """降级产出：基线条目 + 待人工抽取队列（保留片段锚点）。"""

    baseline_items: list[dict[str, Any]] = field(default_factory=list)
    pending_queue: list[dict[str, Any]] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.baseline_items)


def apply_degradation(items: list[dict[str, Any]]) -> DegradedOutput:
    """把抽取结果切成基线可见 + 待人工队列；只保留 origin=规则基线。"""
    out = DegradedOutput()
    for item in items:
        if item.get("origin") == BASELINE_ORIGIN:
            out.baseline_items.append(item)
        else:
            pending = dict(item)
            pending.setdefault("reason", "模型不可达，待人工抽取")
            out.pending_queue.append(pending)
    return out


def assert_writeback_allowed(state: DegradationState) -> None:
    """写回闸口：降级模式下直接拒，调用方不得发起任何网络调用。"""
    if state.active:
        raise WritebackLockedError(
            state.banner_text + "；模型恢复并重新签认口径后自动解锁"
        )


def guarded_writeback(
    state: DegradationState, send: Callable[[], Any]
) -> Any:
    """降级时拒绝且不调用 send（零网络）；否则透传 send 的返回。"""
    assert_writeback_allowed(state)
    return send()


def guarded_transfer(
    state: DegradationState, send: Callable[[], Any]
) -> Any:
    """降级时督办转办同样拒绝且零网络调用。"""
    assert_writeback_allowed(state)
    return send()
