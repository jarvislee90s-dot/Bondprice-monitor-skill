from __future__ import annotations

from datetime import date
import pytest

from bondmon.config import Credentials
from bondmon.sources.api import ApiError, BASIC_PATH, DmApi, OUTSTANDING_PATH, VALUATION_PATH


class FakeQuantClient:
    def __init__(self, responder=None):
        self.calls = []
        self.responder = responder or (lambda data, path: [])

    def post_data(self, data, api_path):
        self.calls.append((api_path, data))
        return self.responder(data, api_path)


def test_valuation_batches_by_200_and_windows_by_7_days():
    fake = FakeQuantClient(lambda d, p: [{"security_id": d["security_id_list"][0]}])
    api = DmApi(Credentials("k", "s", "env"), client=fake)
    codes = [f"B{i}.IB" for i in range(205)]
    rows = api.valuation(codes, 1, date(2026, 12, 1), date(2026, 12, 10))
    assert len(fake.calls) == 4  # 2 batches * 2 windows
    assert fake.calls[0][0] == VALUATION_PATH
    assert len(rows) == 4


def test_outstanding_bonds_expands_nested_list_and_pages():
    def responder(data, path):
        assert path == OUTSTANDING_PATH
        offset = data.get("offset", 0)
        if offset == 0:
            return [{"list": [{"security_id": f"B{i}.IB"} for i in range(200)], "max_offset": 200}]
        return [{"list": [{"security_id": "B200.IB"}], "max_offset": 201}]

    api = DmApi(Credentials("k", "s", "env"), client=FakeQuantClient(responder))
    rows = api.outstanding_bonds(issuer_full_name="测试主体")
    assert len(rows) == 201 and rows[-1]["security_id"] == "B200.IB"


def test_error_classification_no_subscription_and_permission():
    fake_sub = FakeQuantClient(lambda d, p: (_ for _ in ()).throw(RuntimeError("HTTP 429 GW-000-4006 无订阅套餐")))
    api = DmApi(Credentials("k", "s", "env"), client=fake_sub)
    with pytest.raises(ApiError) as exc:
        api.basic_info(codes=["258315.SH"])
    assert exc.value.kind == "no_subscription"
    assert BASIC_PATH in str(exc.value)

    fake_perm = FakeQuantClient(lambda d, p: (_ for _ in ()).throw(RuntimeError("HTTP 403 无权限")))
    api2 = DmApi(Credentials("k", "s", "env"), client=fake_perm)
    with pytest.raises(ApiError) as exc2:
        api2.basic_info(codes=["258315.SH"])
    assert exc2.value.kind == "permission"
