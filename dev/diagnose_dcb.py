#!/usr/bin/env python3
"""Offline layout diagnostic for DataCore (.dcb) files — mirrors DataCoreBinary parsing without asserting."""

from __future__ import annotations

import argparse
import ctypes
import sys
from pathlib import Path

# Run from repo root: PYTHONPATH=src python dev/diagnose_dcb.py ...
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from scdatatools.forge import dftypes
from scdatatools.forge.dftypes.enums import DataTypes


def diagnose_file(path: Path) -> dict:
    raw_data = memoryview(bytearray(path.read_bytes()))
    file_len = len(raw_data)
    offset = 0

    ctx = type("Ctx", (), {})()
    ctx.raw_data = raw_data

    def _read_and_seek(data_type):
        nonlocal offset
        r = data_type.from_buffer(ctx.raw_data, offset)
        setattr(r, "_dcb", ctx)
        offset += ctypes.sizeof(r)
        return r

    header = _read_and_seek(dftypes.DataCoreHeader)
    ctx.header = header
    ctx.structure_definitions = _read_and_seek(
        dftypes.StructureDefinition * header.structure_definition_count
    )
    ctx.property_definitions = _read_and_seek(
        dftypes.PropertyDefinition * header.property_definition_count
    )
    ctx.enum_definitions = _read_and_seek(dftypes.EnumDefinition * header.enum_definition_count)
    if header.version >= 5:
        mapping_cls = dftypes.DataMappingDefinition32
        mapping_label = "DataMappingDefinition32"
    else:
        mapping_cls = dftypes.DataMappingDefinition16
        mapping_label = "DataMappingDefinition16"
    ctx.data_mapping_definitions = _read_and_seek(mapping_cls * header.data_mapping_definition_count)
    nrec = header.record_definition_count
    if header.version >= 8:
        ctx.records = _read_and_seek(dftypes.Record * nrec)
    else:
        ctx.records = _read_and_seek(dftypes.RecordV6 * nrec)

    value_segments = {}
    for dt, arr in [
        (DataTypes.Int8, ctypes.c_int8 * header.int8_count),
        (DataTypes.Int16, ctypes.c_int16 * header.int16_count),
        (DataTypes.Int32, ctypes.c_int32 * header.int32_count),
        (DataTypes.Int64, ctypes.c_int64 * header.int64_count),
        (DataTypes.UInt8, ctypes.c_uint8 * header.uint8_count),
        (DataTypes.UInt16, ctypes.c_uint16 * header.uint16_count),
        (DataTypes.UInt32, ctypes.c_uint32 * header.uint32_count),
        (DataTypes.UInt64, ctypes.c_uint64 * header.uint64_count),
        (DataTypes.Boolean, ctypes.c_bool * header.boolean_count),
        (DataTypes.Float, ctypes.c_float * header.float_count),
        (DataTypes.Double, ctypes.c_double * header.double_count),
        (DataTypes.GUID, dftypes.GUID * header.guid_count),
        (DataTypes.StringRef, dftypes.StringReference * header.string_count),
        (DataTypes.Locale, dftypes.LocaleReference * header.locale_count),
        (DataTypes.EnumChoice, dftypes.EnumChoice * header.enum_count),
        (DataTypes.StrongPointer, dftypes.StrongPointer * header.strong_value_count),
        (DataTypes.WeakPointer, dftypes.WeakPointer * header.weak_value_count),
        (DataTypes.Reference, dftypes.Reference * header.reference_count),
        (DataTypes.EnumValueName, dftypes.StringReference * header.enum_option_name_count),
    ]:
        start = offset
        _read_and_seek(arr)
        value_segments[dt.name] = {"start": start, "size": offset - start}

    text_offset = offset
    offset += header.text_length
    text_offset2 = offset
    offset += header.text_length2

    blob_start = offset
    mapping_details = []
    bad_indices = []
    total_instances = 0
    for mi, mapping in enumerate(ctx.data_mapping_definitions):
        si = mapping.structure_index
        if si >= header.structure_definition_count:
            bad_indices.append((mi, si))
        struct_def = ctx.structure_definitions[si]
        struct_size = struct_def.calculated_data_size
        chunk_size = mapping.structure_count * struct_size
        mapping_details.append(
            {
                "index": mi,
                "structure_index": si,
                "structure_count": mapping.structure_count,
                "calculated_data_size": struct_size,
                "chunk_bytes": chunk_size,
            }
        )
        total_instances += mapping.structure_count
        for _ in range(mapping.structure_count):
            offset += struct_size

    offset_after_structure_blob = offset

    delta = file_len - offset
    return {
        "path": str(path),
        "file_len": file_len,
        "offset_after_structure_blob": offset_after_structure_blob,
        "offset_final": offset,
        "delta": delta,
        "header_version": header.version,
        "mapping_entry_type": mapping_label,
        "structure_definition_count": header.structure_definition_count,
        "property_definition_count": header.property_definition_count,
        "enum_definition_count": header.enum_definition_count,
        "data_mapping_definition_count": header.data_mapping_definition_count,
        "record_definition_count": header.record_definition_count,
        "text_length": header.text_length,
        "text_length2": header.text_length2,
        "blob_start": blob_start,
        "mapping_details": mapping_details[:15],
        "mapping_tail_count": max(0, len(mapping_details) - 15),
        "bad_structure_indices": bad_indices,
        "total_mapped_instances": total_instances,
    }


def main():
    ap = argparse.ArgumentParser(description="Diagnose DataCoreBinary layout vs file size")
    ap.add_argument("dcb_files", nargs="+", type=Path, help=".dcb files to analyze")
    args = ap.parse_args()

    for p in args.dcb_files:
        if not p.is_file():
            print(f"SKIP (not a file): {p}", file=sys.stderr)
            continue
        d = diagnose_file(p)
        print(f"\n=== {d['path']} ===")
        print(
            f"  file_len={d['file_len']:,}  offset_after_structure_blob={d['offset_after_structure_blob']:,} "
            f"offset_final={d['offset_final']:,}  delta={d['delta']:,}"
        )
        print(f"  header.version={d['header_version']}  mapping_entries={d['mapping_entry_type']}")
        print(
            f"  counts: struct_defs={d['structure_definition_count']:,} props={d['property_definition_count']:,} "
            f"enums={d['enum_definition_count']:,} mappings={d['data_mapping_definition_count']:,} "
            f"records={d['record_definition_count']:,}"
        )
        print(f"  text_length={d['text_length']:,}  text_length2={d['text_length2']:,}  blob_start={d['blob_start']:,}")
        print(f"  total_mapped_instances={d['total_mapped_instances']:,}")
        if d["bad_structure_indices"]:
            print(f"  INVALID mapping structure_index (out of range): {d['bad_structure_indices'][:20]}")
        print("  first mappings:")
        for m in d["mapping_details"]:
            print(
                f"    [{m['index']}] struct_idx={m['structure_index']} count={m['structure_count']} "
                f"instance_size={m['calculated_data_size']} chunk={m['chunk_bytes']}"
            )
        if d["mapping_tail_count"]:
            print(f"    ... ({d['mapping_tail_count']} more mappings)")
        if d["delta"] == 0:
            print("  RESULT: layout matches file size (OK)")
        elif d["delta"] > 0:
            print(f"  RESULT: {d['delta']:,} trailing bytes not accounted for (offset < file_len)")
            for align in (4, 8, 16):
                if d["delta"] % align == 0:
                    print(f"    hint: delta is divisible by {align}")
        else:
            print(f"  RESULT: offset exceeds file by {-d['delta']:,} (over-count / corrupt header)")


if __name__ == "__main__":
    main()
