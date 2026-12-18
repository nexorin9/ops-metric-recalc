"""口径表签认与版本绑定：未签认条目不可勾选写回。

口径是运营部与财务科共同认的事：签认列 + 生效期 + 版本号写进表，
未签认条目在界面上不可勾选写回。
"""

from __future__ import annotations

from dataclasses import dataclass

from .recalc import CaliberSpec


@dataclass(frozen=True)
class SignoffStatus:
    signed: bool
    missing: tuple[str, ...]
    version_ok: bool
    reason: str = ""


def check_signoff(spec: CaliberSpec) -> SignoffStatus:
    """校验一条口径是否已双签且版本可用。"""
    missing: list[str] = []
    # confirmed_by 格式：同时含「运营」与「财务」才算双签
    confirmed = spec.confirmed_by or ""
    if "运营" not in confirmed:
        missing.append("运营部统计员签认")
    if "财务" not in confirmed:
        missing.append("财务科成本会计签认")
    if not spec.confirmed_at:
        missing.append("签认时间")
    if not spec.effective_period:
        missing.append("生效期")
    version_ok = spec.caliber_version >= 1
    signed = not missing
    return SignoffStatus(
        signed=signed,
        missing=tuple(missing),
        version_ok=version_ok,
        reason="" if signed else "缺：" + "、".join(missing),
    )


def writable(spec: CaliberSpec) -> bool:
    """是否可写回：双签齐全 + 版本有效。"""
    status = check_signoff(spec)
    return status.signed and status.version_ok


def assert_version_monotonic(current: int, incoming: int) -> None:
    """写回版本必须严格递增，否则拒绝（防版本回退）。"""
    if incoming <= current:
        raise ValueError(f"版本回退被拒：当前 v{current}，写回 v{incoming}（须 > 当前版本）")
