import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts.annotate_frames import build_annotator, load_classes, load_kept_frames


class AnnotatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "frames").mkdir()
        (self.root / "frames" / "f1.jpg").write_bytes(b"synthetic image placeholder")
        self.manifest = self.root / "manifest.csv"
        with self.manifest.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=[
                "frame_id", "image_path", "split", "source_video_id",
                "session_id", "archer_id", "timestamp_ms"])
            writer.writeheader()
            writer.writerow({"frame_id": "f1", "image_path": "frames/f1.jpg",
                             "split": "quarantine", "source_video_id": "v1",
                             "session_id": "s1", "archer_id": "a1", "timestamp_ms": "1200"})
        self.decisions = self.root / "decisions.csv"
        with self.decisions.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=["frame_id", "decision"])
            writer.writeheader()
            writer.writerow({"frame_id": "f1", "decision": "keep"})
        self.classes = self.root / "classes.json"
        self.classes.write_text(json.dumps({"classes": [
            {"id": 0, "name": "bow", "display_name": "Arco"}]}), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_kept_frame(self):
        rows = load_kept_frames(self.manifest, self.decisions, self.root)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["frame_id"], "f1")
        self.assertEqual(rows[0]["source_video_id"], "v1")

    def test_builds_html_with_class_and_frame(self):
        output = self.root / "annotator.html"
        count, class_count = build_annotator(
            self.manifest, self.decisions, self.classes, self.root, output)
        page = output.read_text(encoding="utf-8")
        self.assertEqual((count, class_count), (1, 1))
        self.assertIn("Anotador visual COCO", page)
        self.assertIn("frames/f1.jpg", page)
        self.assertIn("Arco", page)
        self.assertIn("Exportar COCO JSON", page)
        self.assertIn("Control de componentes del fotograma", page)
        self.assertIn("component_checklist", page)
        self.assertIn("occluded", page)
        self.assertIn("Confirmar revisión visual", page)
        self.assertIn("falta confirmar revisión", page)
        self.assertIn("No se puede exportar", page)
        self.assertIn("profileByFrame", page)

    def test_rejects_path_escape(self):
        with self.manifest.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=["frame_id", "image_path", "split"])
            writer.writeheader()
            writer.writerow({"frame_id": "f1", "image_path": "../outside.jpg", "split": "quarantine"})
        with self.assertRaises(ValueError):
            load_kept_frames(self.manifest, self.decisions, self.root)

    def test_rejects_duplicate_class_ids(self):
        self.classes.write_text(json.dumps({"classes": [
            {"id": 0, "name": "bow"}, {"id": 0, "name": "string"}]}), encoding="utf-8")
        with self.assertRaises(ValueError):
            load_classes(self.classes)


    def test_editor_contains_edit_and_persistence_controls(self):
        output = self.root / "annotator.html"
        build_annotator(self.manifest, self.decisions, self.classes, self.root, output)
        page = output.read_text(encoding="utf-8")
        self.assertIn("gesture==='move'", page)
        self.assertIn("mode:corner?'resize':'move'", page)
        self.assertIn("localStorage.setItem", page)
        self.assertIn("Eliminar seleccionada", page)
if __name__ == "__main__":
    unittest.main()
