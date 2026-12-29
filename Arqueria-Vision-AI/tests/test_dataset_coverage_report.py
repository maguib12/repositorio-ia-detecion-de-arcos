import csv, json, tempfile, unittest
from pathlib import Path
from scripts.dataset_coverage_report import build_report

class CoverageReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        self.classes = self.root / 'classes.json'
        self.classes.write_text(json.dumps({'classes':[{'id':0,'name':'string'},{'id':1,'name':'arrow'}]}), encoding='utf-8')
        self.coco = self.root / 'train.json'
        self.coco.write_text(json.dumps({'info':{'profile':'recurve'},
            'images':[{'id':1,'file_name':'a.jpg','session_id':'s1','source_video_id':'v1','archer_id':'a1','archery_profile':'recurve','camera_view':'left_side'},
                      {'id':2,'file_name':'b.jpg','session_id':'s2','source_video_id':'v2','archer_id':'a2','archery_profile':'recurve','camera_view':'front'}],
            'categories':[{'id':1,'name':'string'},{'id':2,'name':'arrow'}],
            'annotations':[{'id':1,'image_id':1,'category_id':1},{'id':2,'image_id':1,'category_id':2}]}), encoding='utf-8')
        self.manifest = self.root / 'manifest.csv'
        with self.manifest.open('w', newline='', encoding='utf-8') as h:
            w = csv.DictWriter(h, fieldnames=['annotation_file','annotation_image_id']); w.writeheader()
            w.writerow({'annotation_file':'train.json','annotation_image_id':'1'})
            w.writerow({'annotation_file':'train.json','annotation_image_id':'999'})
    def tearDown(self): self.tmp.cleanup()
    def test_reports_class_counts_and_diversity(self):
        report = build_report(self.classes, self.manifest, [self.coco], min_instances=1, min_images=1)
        by_name = {row['class_name']:row for row in report['classes']}
        self.assertEqual(by_name['string']['instances'], 1)
        self.assertEqual(by_name['string']['unique_sessions'], 1)
        self.assertEqual(by_name['string']['camera_views'], {'left_side':1})
        self.assertEqual(report['summary']['unique_sessions'], 2)
        self.assertEqual(report['diversity']['images_by_profile'], {'recurve':2})
        self.assertEqual(report['manifest_links']['matched'], 1)
        self.assertEqual(len(report['manifest_links']['unmatched']), 1)
        self.assertEqual(report['empty_image_count'], 1)
    def test_low_class_coverage_is_warning_not_integrity_error(self):
        report = build_report(self.classes, self.manifest, [self.coco])
        self.assertEqual(report['summary']['classes_below_advisory_target'], 2)
        self.assertEqual(len(report['warnings']), 2)
        self.assertEqual(report['issues'], [])
    def test_threshold_must_be_positive(self):
        with self.assertRaisesRegex(ValueError, 'positive'): build_report(self.classes, self.manifest, [self.coco], 0, 20)

if __name__ == '__main__': unittest.main()