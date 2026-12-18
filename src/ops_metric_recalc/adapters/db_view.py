"""Oracle 只读视图适配器：连不上 / 无权限 / GB18030 / 列改名四类失败路径。

SELECT ... FROM v_ops_indicator_value WHERE period=:p（只读账号）。
凭据取自 OPS_DB_DSN / OPS_DB_USER / OPS_DB_PASSWORD。区分「连不上」与
「连上了但无 SELECT 权限」两类错误；非 UTF-8 回退 GB18030 解码；列改名/列序
变按期望列名比对报错。oracledb 为可选依赖，未安装给安装提示而非崩栈。
"""

from __future__ import annotations

import os
from typing import Callable

from ..indicator_table import IndicatorFact
from .base import AdapterError, BaseAdapter, normalize_source_ref

EXPECTED_COLUMNS = (
    "INDICATOR_CODE", "PERIOD", "VALUE", "UNIT", "CALIBER_CODE", "CALIBER_VERSION"
)
SQL = "SELECT * FROM v_ops_indicator_value WHERE period=:p"


class DbViewAdapter(BaseAdapter):
    """数据库只读视图适配器。``rows_provider`` 可注入替身。"""

    def __init__(self, rows_provider: Callable | None = None) -> None:
        self._provider = rows_provider

    @property
    def source_kind(self) -> str:
        return "db_view"

    def _connect(self) -> None:
        dsn = os.environ.get("OPS_DB_DSN", "").strip()
        user = os.environ.get("OPS_DB_USER", "").strip()
        pwd = os.environ.get("OPS_DB_PASSWORD", "").strip()
        if not dsn or not user or not pwd:
            raise AdapterError(
                "OPS_DB_DSN / OPS_DB_USER / OPS_DB_PASSWORD 未配置", "CREDENTIAL_MISSING"
            )

    def _decode(self, value: object) -> str:
        """列值非 UTF-8 时回退 GB18030 解码（ZHS16GBK 生僻字科室名）。"""
        if isinstance(value, bytes):
            for enc in ("utf-8", "gb18030"):
                try:
                    return value.decode(enc)
                except UnicodeDecodeError:
                    continue
            raise AdapterError("列值编码无法识别（试过 utf-8 / gb18030）", "ENCODING")
        return str(value or "")

    def fetch(self, period: str) -> list[IndicatorFact]:
        self._connect()
        if self._provider is not None:
            columns, rows, status = self._provider(period)
        else:
            columns, rows, status = self._query_real(period)
        if status == "no_permission":
            raise AdapterError("连上了但无 SELECT 权限：检查只读账号授权", "NO_SELECT_PRIVILEGE")
        if status == "connection_failed":
            raise AdapterError("连不上 Oracle 视图：检查 DSN / 网络 / 监听", "CONNECTION_FAILED")
        if not rows:
            return []
        header = [str(h).upper() for h in columns]
        missing = [c for c in EXPECTED_COLUMNS if c not in header]
        if missing:
            raise AdapterError(
                f"视图列改名/列序变：缺列 {missing}，期望 {list(EXPECTED_COLUMNS)}", "COLUMN_RENAMED"
            )
        facts: list[IndicatorFact] = []
        for row in rows:
            try:
                facts.append(IndicatorFact(
                    indicator_code=self._decode(row["INDICATOR_CODE"]),
                    period=self._decode(row["PERIOD"]),
                    value=float(row["VALUE"]),
                    unit=self._decode(row.get("UNIT")),
                    caliber_code=self._decode(row["CALIBER_CODE"]),
                    caliber_version=int(row["CALIBER_VERSION"]),
                    source_ref=normalize_source_ref(self.source_kind, "v_ops_indicator_value"),
                    components={
                        self._decode(k): float(v) for k, v in (row.get("COMPONENTS") or {}).items()
                    },
                ))
            except (ValueError, TypeError) as exc:
                raise AdapterError(f"列值类型不符：{exc}", "TYPE_MISMATCH") from exc
        return facts

    def _query_real(self, period: str) -> tuple[list[str], list[dict], str]:
        try:
            import oracledb  # type: ignore
        except ImportError as exc:
            raise AdapterError("缺少 oracledb（可选依赖）：pip install oracledb", "MISSING_DEP") from exc
        try:
            conn = oracledb.connect(
                dsn=os.environ["OPS_DB_DSN"],
                user=os.environ["OPS_DB_USER"],
                password=os.environ["OPS_DB_PASSWORD"],
            )
        except Exception as exc:  # noqa: BLE001
            raise AdapterError(f"连不上 Oracle 视图：{exc}", "CONNECTION_FAILED") from exc
        try:
            cursor = conn.cursor()
            cursor.execute(SQL, p=period)
            columns = [col[0] for col in cursor.description]
            rows = [dict(zip(columns, r)) for r in cursor.fetchall()]
            return columns, rows, "ok"
        except Exception as exc:  # noqa: BLE001
            if "ORA-00942" in str(exc) or "not exist" in str(exc).lower():
                return [], [], "no_permission"
            raise AdapterError(f"查询视图失败：{exc}", "QUERY_FAILED") from exc
        finally:
            conn.close()
