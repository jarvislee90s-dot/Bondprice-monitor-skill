"""DM PythonAPI wrapper: valuation (7d windows), outstanding_bonds (paged), basic_info."""
from __future__ import annotations

from datetime import date
import time
from typing import Any

import requests

from bondmon.config import Credentials
from bondmon.util import chunks, clean_records, date_windows

PREFIX = "/dm-quant-func-service/api/v1"
VALUATION_PATH = f"{PREFIX}/bond/valuation/data"
OUTSTANDING_PATH = f"{PREFIX}/bond/basic-info/outstanding-bonds"
BASIC_PATH = f"{PREFIX}/bond/basic-info/info"


class ApiError(Exception):
    def __init__(self, message: str, kind: str = "other") -> None:
        super().__init__(message)
        self.kind = kind


def _classify_error(exc: Exception) -> str:
    msg = str(exc)
    if "GW-000-4006" in msg or "无订阅套餐" in msg:
        return "no_subscription"
    if "403" in msg or "权限" in msg:
        return "permission"
    if "429" in msg or "限流" in msg:
        return "rate_limit"
    if isinstance(exc, (requests.ConnectionError, requests.Timeout, ConnectionError, TimeoutError)):
        return "network"
    return "other"


class DmApi:
    def __init__(self, creds: Credentials, client: Any = None) -> None:
        self._creds = creds
        if client is None:
            from dm_quant_api_client import DMQuantApiClient

            self._client = DMQuantApiClient(
                app_key=creds.app_key,
                app_secret=creds.app_secret,
                pythonic=True,
            )
        else:
            self._client = client

    def _post(self, data: dict[str, Any], path: str) -> list[dict[str, Any]]:
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                raw = self._client.post_data(data, api_path=path)
                return clean_records(raw)
            except Exception as exc:  # noqa: BLE001
                kind = _classify_error(exc)
                if kind in ("no_subscription", "permission", "rate_limit"):
                    raise ApiError(f"{path} 调用失败 ({kind})", kind=kind) from exc
                last_exc = exc
                if attempt < 2 and kind == "network":
                    time.sleep(0.2 * (attempt + 1))
                    continue
                raise ApiError(f"{path} 调用失败: {type(exc).__name__}", kind=kind) from exc
        raise ApiError(f"{path} 调用失败: {type(last_exc).__name__}", kind="other")

    def valuation(
        self, codes: list[str], source: int, start: date, end: date
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for batch in chunks(codes, 200):
            for ws, we in date_windows(start, end, 7):
                out.extend(
                    self._post(
                        {
                            "security_id_list": batch,
                            "valuation_source": source,
                            "start_date": ws.isoformat(),
                            "end_date": we.isoformat(),
                        },
                        VALUATION_PATH,
                    )
                )
        return out

    def outstanding_bonds(
        self, issuer_full_name: str | None = None, society_code: str | None = None
    ) -> list[dict[str, Any]]:
        base: dict[str, Any] = {"limit": 200}
        if society_code:
            base["society_code"] = society_code
        elif issuer_full_name:
            base["issuer_full_name"] = issuer_full_name

        out: list[dict[str, Any]] = []
        offset = 0
        while True:
            rows = self._post({**base, "offset": offset}, OUTSTANDING_PATH)
            if not rows:
                break
            page_items: list[dict[str, Any]] = []
            for r in rows:
                nested = r.get("list")
                if isinstance(nested, list):
                    page_items.extend(x for x in nested if isinstance(x, dict))
                else:
                    page_items.append(r)
            out.extend(page_items)
            if len(page_items) < 200:
                break
            offset += len(page_items)
        return out

    def basic_info(
        self, codes: list[str] | None = None, short_names: list[str] | None = None
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if codes:
            for batch in chunks(codes, 200):
                out.extend(self._post({"security_id_list": batch}, BASIC_PATH))
        elif short_names:
            for batch in chunks(short_names, 200):
                out.extend(self._post({"sec_short_name_list": batch}, BASIC_PATH))
        return out
