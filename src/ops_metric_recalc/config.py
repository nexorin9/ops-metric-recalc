"""凭据位与环境配置：16 个环境变量，仓库内不存真实凭据。

读取顺序：进程环境变量 > .env 文件（同目录）。缺失项不静默兜底，
而是交给 doctor 子命令逐项报出变量名（见 CLAUDE.md「外部依赖处理」）。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# 环境变量清单：(变量名, 默认值, 是否敏感, 说明)
ENV_SPEC: tuple[tuple[str, str, bool, str], ...] = (
    ("OPS_BASE_URL", "", False, "运营统计接口基址，如 https://ops.hospital.local"),
    ("OPS_API_TOKEN", "", True, "运营统计接口访问令牌"),
    ("FIN_BASE_URL", "", False, "财务口径接口基址"),
    ("FIN_API_TOKEN", "", True, "财务口径接口访问令牌"),
    ("OA_BASE_URL", "", False, "督办转办接口基址"),
    ("OA_API_TOKEN", "", True, "督办转办接口访问令牌"),
    ("OPS_DB_DSN", "", False, "Oracle 只读视图连接串"),
    ("OPS_DB_USER", "", False, "Oracle 只读账号"),
    ("OPS_DB_PASSWORD", "", True, "Oracle 只读口令"),
    ("MODEL_BASE_URL", "", False, "院内 OpenAI 兼容推理服务基址"),
    ("MODEL_API_KEY", "", True, "推理服务访问令牌"),
    ("MODEL_NAME", "", False, "推理服务模型名"),
    ("MODEL_TIMEOUT_S", "30", False, "推理调用超时秒数"),
    ("MODEL_MAX_RETRIES", "2", False, "429/5xx 退避重试次数"),
    ("ASR_MODEL_DIR", "", False, "本地离线 ASR 权重目录"),
    ("MEETING_INBOX_DIR", "", False, "会议投递根目录（含各场会子目录）"),
)


def load_dotenv(path: Path) -> None:
    """极简 .env 读取；已存在的环境变量优先，不覆盖。"""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class Config:
    """运行期配置快照。凭据位一律来自环境变量，缺项显式可见。"""

    values: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, env_file: Path | None = None) -> "Config":
        if env_file is not None:
            load_dotenv(env_file)
        return cls({name: os.environ.get(name, default) for name, default, _, _ in ENV_SPEC})

    def get(self, name: str) -> str:
        return self.values.get(name, "")

    def missing(self) -> list[tuple[str, str, bool, str]]:
        """返回尚未配置的环境变量清单（含变量名与说明，供 doctor 报出）。"""
        return [spec for spec in ENV_SPEC if not self.values.get(spec[0]) and not spec[2] is None and not self.values.get(spec[0])]


def missing_required(config: Config, names: list[str]) -> list[str]:
    """指定变量中未配置的项（只看非空判定）。"""
    return [n for n in names if not config.get(n)]
