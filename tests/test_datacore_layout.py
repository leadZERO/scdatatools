"""Smoke tests for DataCore layout when real `.dcb` paths are provided via env vars."""

import ctypes
import os
from pathlib import Path

import pytest

from scdatatools.forge import DataCoreBinary
from scdatatools.forge import dftypes


def _dcb_paths():
    v6 = os.environ.get("GAME_DCB_V6")
    v8 = os.environ.get("GAME_DCB_V8")
    return (
        Path(v6).expanduser() if v6 else None,
        Path(v8).expanduser() if v8 else None,
    )


@pytest.mark.skipif(not os.environ.get("GAME_DCB_V6"), reason="Set GAME_DCB_V6 to a v6 Game*.dcb for this test")
def test_datacore_v6_loads():
    p, _ = _dcb_paths()
    assert p.is_file(), p
    dcb = DataCoreBinary(str(p))
    assert dcb.header.version < 8
    assert len(dcb.records) == dcb.header.record_definition_count
    assert ctypes.sizeof(dftypes.RecordV6) == 32
    assert ctypes.sizeof(dftypes.Record) == 36
    r0 = dcb.records[0]
    assert r0.filename_offset < dcb.header.text_length
    assert r0.structure_index < dcb.header.structure_definition_count


@pytest.mark.skipif(not os.environ.get("GAME_DCB_V8"), reason="Set GAME_DCB_V8 to a v8 Game*.dcb for this test")
def test_datacore_v8_loads():
    _, p = _dcb_paths()
    assert p.is_file(), p
    dcb = DataCoreBinary(str(p))
    assert dcb.header.version >= 8
    assert len(dcb.records) == dcb.header.record_definition_count
    r0 = dcb.records[0]
    assert r0.filename_offset < dcb.header.text_length
    assert r0.structure_index < dcb.header.structure_definition_count


@pytest.mark.skipif(
    not (os.environ.get("GAME_DCB_V6") and os.environ.get("GAME_DCB_V8")),
    reason="Set both GAME_DCB_V6 and GAME_DCB_V8 to compare",
)
def test_v6_v8_entity_counts_reasonable():
    p6, p8 = _dcb_paths()
    d6 = DataCoreBinary(str(p6))
    d8 = DataCoreBinary(str(p8))
    assert len(d6.entities) > 1000
    assert len(d8.entities) > 1000
