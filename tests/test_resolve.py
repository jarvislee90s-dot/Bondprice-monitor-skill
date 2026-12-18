from __future__ import annotations

from bondmon.resolve import resolve_targets
from bondmon.sources.api import ApiError


class FakeApi:
    def __init__(self, basic_rows=None, out_rows=None, fail_out=False):
        self.basic_rows = basic_rows or []
        self.out_rows = out_rows or []
        self.fail_out = fail_out

    def basic_info(self, codes=None, short_names=None):
        return self.basic_rows

    def outstanding_bonds(self, issuer_full_name=None, society_code=None):
        if self.fail_out:
            raise ApiError("forbidden", kind="permission")
        return self.out_rows


class FakeMcp:
    def __init__(self, out_rows=None, basic_rows=None):
        self.out_rows = out_rows or []
        self.basic_rows = basic_rows or []

    def outstanding_bonds(self, issuer_full_name):
        return self.out_rows

    def basic_info(self, codes):
        return self.basic_rows


def test_resolve_exact_code_and_short_name_ambiguity():
    api = FakeApi(basic_rows=[{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "issuer_name": "鲁南发展"}])
    res = resolve_targets(api, FakeMcp(), bonds=["258315.SH"], issuers=[])
    assert len(res.bonds) == 1
    assert res.bonds[0].security_id == "258315.SH" and res.bonds[0].sec_short_name == "25枣庄01"

    api_multi = FakeApi(basic_rows=[
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01"},
        {"security_id": "258316.SH", "sec_short_name": "25枣庄01"},
    ])
    res2 = resolve_targets(api_multi, FakeMcp(), bonds=["25枣庄01"], issuers=[])
    assert res2.ambiguities[0].kind == "multiple"


def test_resolve_issuer_mcp_fallback_and_not_found():
    api = FakeApi(fail_out=True)
    mcp = FakeMcp(out_rows=[
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "issuer_name": "鲁南发展", "society_code": "91370400MA3QPALU9G"}
    ])
    res = resolve_targets(api, mcp, bonds=[], issuers=["鲁南发展"])
    assert len(res.issuers) == 1 and res.issuers[0].society_code == "91370400MA3QPALU9G"

    res_none = resolve_targets(FakeApi(), FakeMcp(), bonds=["999999.IB"], issuers=[])
    assert res_none.ambiguities[0].kind == "not_found"
