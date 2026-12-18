"""写回回滚与版本回退：再写回上一个 caliber_version，不删记录。

写错口径要能退回去，但历史不能被抹掉：回滚 = 再写回上一版本，版本继续单调
递增。回滚记录写进回执链，事件类型标 rollback，带被回滚的目标版本号。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RollbackRequest:
    indicator_code: str
    current_version: int
    target_version: int
    target_content: dict

    @property
    def next_version(self) -> int:
        """回滚写回的版本号 = 当前版本 + 1（继续单调递增）。"""
        return self.current_version + 1


def prepare_rollback(
    indicator_code: str,
    current_version: int,
    target_version: int,
    target_content: dict,
) -> RollbackRequest:
    """构造回滚请求；目标版本必须低于当前版本（回滚到过去）。"""
    if target_version >= current_version:
        raise ValueError(
            f"目标版本 v{target_version} 不低于当前 v{current_version}，不是回滚"
        )
    return RollbackRequest(
        indicator_code=indicator_code,
        current_version=current_version,
        target_version=target_version,
        target_content=dict(target_content),
    )


def rollback_payload(request: RollbackRequest, updated_by: str) -> dict:
    """回滚的写回 payload：内容取历史版本，版本号取 next_version。"""
    payload = dict(request.target_content)
    payload["caliber_version"] = request.next_version
    payload["updated_by"] = updated_by
    return payload
