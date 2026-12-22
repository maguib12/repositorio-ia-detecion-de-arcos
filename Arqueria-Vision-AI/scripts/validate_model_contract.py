#!/usr/bin/env python3
"""Validate the class taxonomy and model input/output contract."""
import argparse
import json
from pathlib import Path


def validate_classes(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    errors = []
    classes = data.get("classes") if isinstance(data, dict) else None
    if not isinstance(classes, list) or not classes:
        return ["classes must be a non-empty list"]
    ids, names = set(), set()
    for index, item in enumerate(classes):
        if not isinstance(item, dict):
            errors.append(f"classes[{index}] must be an object")
            continue
        cid, name, display = item.get("id"), item.get("name"), item.get("display_name")
        if not isinstance(cid, int) or isinstance(cid, bool) or cid < 0:
            errors.append(f"classes[{index}].id must be a non-negative integer")
        elif cid in ids:
            errors.append(f"duplicate class id: {cid}")
        else:
            ids.add(cid)
        if not isinstance(name, str) or not name.strip() or name != name.strip():
            errors.append(f"classes[{index}].name must be a trimmed, non-empty string")
        elif name in names:
            errors.append(f"duplicate class name: {name}")
        else:
            names.add(name)
        if not isinstance(display, str) or not display.strip():
            errors.append(f"classes[{index}].display_name must be a non-empty string")
    if ids and ids != set(range(len(classes))):
        errors.append("class IDs must be contiguous and zero-based")
    return errors


def validate_contract(path, allow_draft=False):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    errors = []
    if not isinstance(data, dict):
        return ["contract must be a JSON object"]
    inp = data.get("input", {})
    if not isinstance(inp, dict):
        return ["input must be an object"]
    expected = {"layout": "NCHW", "channels": 3, "color_order": "RGB", "dtype": "float32"}
    for key, value in expected.items():
        if inp.get(key) != value:
            errors.append(f"input.{key} must be {value!r}")
    for key in ("width", "height"):
        value = inp.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            errors.append(f"input.{key} must be a positive integer")
    norm = inp.get("normalization")
    unresolved = not isinstance(norm, str) or not norm.strip() or "must match" in norm.lower() or "document" in norm.lower()
    if unresolved and not allow_draft:
        errors.append("input.normalization is unresolved; document the exact preprocessing values")
    outputs = data.get("outputs", {})
    if not isinstance(outputs, dict):
        errors.append("outputs must be an object")
    else:
        semantics = outputs.get("expected_semantics")
        required = {"class_ids", "boxes_xyxy", "confidence_scores"}
        if not isinstance(semantics, list) or not required.issubset(set(semantics)):
            errors.append("outputs.expected_semantics must include class_ids, boxes_xyxy and confidence_scores")
        if outputs.get("coordinate_space") != "Original image pixel coordinates after postprocessing":
            coord = outputs.get("coordinate_space")
            if not isinstance(coord, str) or not coord.strip() or "verify" in coord.lower():
                if not allow_draft:
                    errors.append("outputs.coordinate_space is unresolved; specify the exact postprocessed coordinate space")
    runtime = data.get("runtime", {})
    if not isinstance(runtime, dict) or runtime.get("target") != "onnxruntime-web":
        errors.append("runtime.target must be 'onnxruntime-web'")
    validation = data.get("validation", {})
    for key in ("onnx_checker_required", "compare_against_pytorch", "fixed_test_images_required", "record_max_abs_error", "record_detection_agreement"):
        if not isinstance(validation, dict) or validation.get(key) is not True:
            errors.append(f"validation.{key} must be true")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classes", type=Path, default=Path("configs/classes.json"))
    parser.add_argument("--contract", type=Path, default=Path("configs/export-contract.json"))
    parser.add_argument("--allow-draft", action="store_true", help="allow unresolved preprocessing/postprocessing fields")
    args = parser.parse_args()
    errors = validate_classes(args.classes) + validate_contract(args.contract, args.allow_draft)
    if errors:
        for error in errors:
            print("ERROR: " + error)
        return 1
    print("Configuration validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
