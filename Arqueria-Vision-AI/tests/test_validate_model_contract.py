import json
import tempfile
import unittest
from pathlib import Path

from scripts.validate_model_contract import validate_classes, validate_contract


class ModelContractValidationTests(unittest.TestCase):
    def write_json(self, root, name, data):
        path = root / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def valid_classes(self):
        return {"classes": [
            {"id": 0, "name": "bow", "display_name": "Arco"},
            {"id": 1, "name": "string", "display_name": "Cuerda"},
        ]}

    def valid_contract(self):
        return {
            "input": {"layout": "NCHW", "channels": 3, "color_order": "RGB",
                      "width": 640, "height": 640, "dtype": "float32",
                      "normalization": "RGB float32 scaled to [0,1]; mean=[0,0,0], std=[1,1,1]; resize=letterbox 640x640"},
            "outputs": {"expected_semantics": ["class_ids", "boxes_xyxy", "confidence_scores"],
                        "coordinate_space": "Original image pixel coordinates after postprocessing"},
            "runtime": {"target": "onnxruntime-web"},
            "validation": {k: True for k in ("onnx_checker_required", "compare_against_pytorch",
                          "fixed_test_images_required", "record_max_abs_error", "record_detection_agreement")},
        }

    def test_accepts_valid_class_taxonomy(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(validate_classes(self.write_json(Path(tmp), "classes.json", self.valid_classes())), [])

    def test_rejects_duplicate_ids_and_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = self.valid_classes()
            data["classes"][1]["id"] = 0
            data["classes"][1]["name"] = "bow"
            errors = validate_classes(self.write_json(Path(tmp), "classes.json", data))
            self.assertTrue(any("duplicate class id" in e for e in errors))
            self.assertTrue(any("duplicate class name" in e for e in errors))

    def test_rejects_negative_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = self.valid_classes()
            data["classes"][0]["id"] = -1
            self.assertTrue(any("non-negative" in e for e in validate_classes(self.write_json(Path(tmp), "classes.json", data))))

    def test_rejects_untrimmed_class_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = self.valid_classes()
            data["classes"][0]["name"] = " bow "
            self.assertTrue(any("trimmed" in e for e in validate_classes(self.write_json(Path(tmp), "classes.json", data))))

    def test_rejects_non_contiguous_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = self.valid_classes()
            data["classes"][1]["id"] = 3
            self.assertTrue(any("contiguous" in e for e in validate_classes(self.write_json(Path(tmp), "classes.json", data))))

    def test_rejects_draft_contract_for_production(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = self.valid_contract()
            data["input"]["normalization"] = "Must match upstream config; document before export."
            path = self.write_json(Path(tmp), "contract.json", data)
            errors = validate_contract(path)
            self.assertTrue(any("normalization is unresolved" in e for e in errors))
            self.assertEqual(validate_contract(path, allow_draft=True), [])

    def test_accepts_fully_specified_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_json(Path(tmp), "contract.json", self.valid_contract())
            self.assertEqual(validate_contract(path), [])


if __name__ == "__main__":
    unittest.main()
