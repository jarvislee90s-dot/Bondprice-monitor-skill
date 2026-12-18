"""Credential loader: process env > project .env > CLI fallback with risk warning."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import sys

from dotenv import dotenv_values

DEFAULT_DOTENV_PATH = Path(__file__).resolve().parents[1] / ".env"

CLI_RISK_WARNING = (
    "[风险提示] 当前凭据来自命令行参数（--app-key/--app-secret）。"
    "密钥会出现在命令行、进程列表与对话/平台日志中；仅用于本次运行，不会落盘。"
    "建议改用环境变量或项目根 .env，若疑泄露请联系 DM 重置 AppSecret。"
)


class CredentialError(Exception):
    """Raised when DM credentials cannot be resolved."""


@dataclass(frozen=True)
class Credentials:
    app_key: str
    app_secret: str
    origin: str  # "env" | "dotenv" | "cli"

    def __repr__(self) -> str:
        return f"Credentials(app_key='***', app_secret='***', origin={self.origin!r})"


def _clean(val: str | None) -> str:
    return (val or "").strip()


def load_credentials(
    cli_key: str | None = None,
    cli_secret: str | None = None,
    dotenv_path: Path = DEFAULT_DOTENV_PATH,
) -> Credentials:
    env_k = _clean(os.environ.get("INNO_APP_KEY"))
    env_s = _clean(os.environ.get("INNO_APP_SECRET"))
    if env_k and env_s:
        return Credentials(app_key=env_k, app_secret=env_s, origin="env")

    if dotenv_path.is_file():
        values = dotenv_values(dotenv_path)
        dot_k = _clean(values.get("INNO_APP_KEY"))
        dot_s = _clean(values.get("INNO_APP_SECRET"))
        if dot_k and dot_s:
            return Credentials(app_key=dot_k, app_secret=dot_s, origin="dotenv")

    arg_k = _clean(cli_key)
    arg_s = _clean(cli_secret)
    if arg_k and arg_s:
        print(CLI_RISK_WARNING, file=sys.stderr)
        return Credentials(app_key=arg_k, app_secret=arg_s, origin="cli")

    raise CredentialError(
        "未找到 DM 凭据。请通过以下任一方式提供 INNO_APP_KEY 与 INNO_APP_SECRET：\n"
        "1. 进程环境变量（DM 云端推荐）：INNO_APP_KEY / INNO_APP_SECRET\n"
        "2. 项目根 .env 文件（本地开发推荐）：参考 .env.example\n"
        "3. 命令行兜底参数（存在日志暴露风险）：--app-key <KEY> --app-secret <SECRET>"
    )
