"""乐观并发：服务端 412 不覆盖，重新拉取并展示双方差异。

口径字典可能被别的岗位同时改过：412 时绝不覆盖，重新拉取当前版本并把双方
差异摆给人工。人工选择「以我的为准重提」或「采纳服务端现值」，前者须带新的
If-Match 版本号重提。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ConflictView:
    my_version: int
    server_version: int
    my_caliber: str
    server_caliber: str
    my_value: float
    server_value: float

    @property
    def differs(self) -> bool:
        return (
            self.my_version != self.server_version
            or self.my_caliber != self.server_caliber
            or self.my_value != self.server_value
        )


def handle_412(
    my_version: int,
    server_version: int,
    my_caliber: str,
    server_caliber: str,
    my_value: float,
    server_value: float,
) -> ConflictView:
    """412 后生成双方差异视图；本地不覆盖任何版本号。"""
    return ConflictView(
        my_version=my_version, server_version=server_version,
        my_caliber=my_caliber, server_caliber=server_caliber,
        my_value=my_value, server_value=server_value,
    )


def resubmit_version(choice: str, server_version: int, my_version: int) -> int:
    """人工选择后的 If-Match 版本号：以我的为准重提须带服务端当前版本+1。"""
    if choice == "mine":
        return server_version + 1
    if choice == "server":
        return server_version
    raise ValueError(f"未知的冲突处置选择：{choice}（可用 mine / server）")
