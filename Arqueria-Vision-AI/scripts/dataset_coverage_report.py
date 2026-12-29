#!/usr/bin/env python3
"""Summarize per-class coverage and dataset diversity from COCO and manifest files."""
import argparse, csv, json
from collections import Counter, defaultdict
from pathlib import Path

def build_report(classes_path, manifest_path, coco_paths, min_instances=50, min_images=20):
    if min_instances < 1 or min_images < 1: raise ValueError('coverage thresholds must be positive')
    config = json.loads(Path(classes_path).read_text(encoding='utf-8'))
    classes = config.get('classes', [])
    if not isinstance(classes, list) or not classes: raise ValueError('classes config must contain a non-empty classes list')
    names = [row.get('name') for row in classes if isinstance(row, dict)]
    if len(names) != len(classes) or any(not isinstance(n, str) or not n.strip() for n in names): raise ValueError('invalid class name')
    if len(set(names)) != len(names): raise ValueError('duplicate class names')
    totals, image_sets = Counter(), defaultdict(set)
    sessions, videos, archers = set(), set(), set()
    class_sessions, class_videos = defaultdict(set), defaultdict(set)
    class_views, class_profiles = defaultdict(Counter), defaultdict(Counter)
    profile_counts, view_counts, split_counts = Counter(), Counter(), Counter()
    issues, empty_images, coco_ids = [], [], {}
    for raw in coco_paths:
        path = Path(raw).resolve(); data = json.loads(path.read_text(encoding='utf-8'))
        if not all(isinstance(data.get(k), list) for k in ('images','annotations','categories')): raise ValueError(str(path) + ': invalid COCO structure')
        id_to_name = {c['id']: c['name'] for c in data['categories'] if isinstance(c, dict) and isinstance(c.get('id'), int) and isinstance(c.get('name'), str)}
        image_by_id = {i['id']: i for i in data['images'] if isinstance(i, dict) and isinstance(i.get('id'), int)}
        coco_ids[str(path)] = set(image_by_id)
        split = path.stem.lower()
        for im in image_by_id.values():
            profile = str(im.get('archery_profile') or data.get('info', {}).get('profile') or 'unknown')
            view = str(im.get('camera_view') or 'unknown')
            profile_counts[profile] += 1; view_counts[view] += 1
            if im.get('session_id'): sessions.add(im['session_id'])
            if im.get('source_video_id'): videos.add(im['source_video_id'])
            if im.get('archer_id'): archers.add(im['archer_id'])
            if split in ('train','val','test'): split_counts[split] += 1
        annotated = set()
        for ann in data['annotations']:
            name = id_to_name.get(ann.get('category_id')) if isinstance(ann, dict) else None
            image_id = ann.get('image_id') if isinstance(ann, dict) else None
            if name not in names or image_id not in image_by_id:
                issues.append(str(path) + ': annotation has unknown category or image'); continue
            im = image_by_id[image_id]; totals[name] += 1; image_sets[name].add(image_id); annotated.add(image_id)
            if im.get('session_id'): class_sessions[name].add(im['session_id'])
            if im.get('source_video_id'): class_videos[name].add(im['source_video_id'])
            class_views[name][str(im.get('camera_view') or 'unknown')] += 1
            class_profiles[name][str(im.get('archery_profile') or data.get('info', {}).get('profile') or 'unknown')] += 1
        for image_id, im in image_by_id.items():
            if image_id not in annotated: empty_images.append({'file': str(path), 'image_id': image_id, 'file_name': im.get('file_name')})
    links = {'rows': 0, 'matched': 0, 'unmatched': []}
    with Path(manifest_path).open(newline='', encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not {'annotation_file','annotation_image_id'}.issubset(reader.fieldnames): raise ValueError('manifest requires annotation_file and annotation_image_id')
        for line, row in enumerate(reader, 2):
            links['rows'] += 1
            try:
                p = str((Path(manifest_path).parent / row['annotation_file']).resolve())
                image_id = int(row['annotation_image_id'])
                if image_id not in coco_ids.get(p, set()): raise ValueError('no match')
                links['matched'] += 1
            except (ValueError, OSError, KeyError): links['unmatched'].append({'line': line})
    rows, warnings = [], []
    for c in classes:
        name = c['name']; count = totals[name]; image_count = len(image_sets[name])
        below = count < min_instances or image_count < min_images
        if below: warnings.append(name + ': below advisory instance/image targets')
        rows.append({'class_id': c.get('id'), 'class_name': name, 'display_name': c.get('display_name', name),
                     'instances': count, 'images_with_class': image_count, 'unique_sessions': len(class_sessions[name]),
                     'unique_videos': len(class_videos[name]), 'camera_views': dict(class_views[name]),
                     'profiles': dict(class_profiles[name]), 'coverage_status': 'below_advisory_target' if below else 'meets_advisory_target'})
    return {'schema_version':'1.0.0','advisory_targets':{'min_instances_per_class':min_instances,'min_images_per_class':min_images},
            'summary':{'configured_classes':len(classes),'total_instances':sum(totals.values()),
                       'classes_with_zero_instances':sum(totals[n] == 0 for n in names),
                       'classes_below_advisory_target':sum(totals[n] < min_instances or len(image_sets[n]) < min_images for n in names),
                       'unique_sessions':len(sessions),'unique_videos':len(videos),'unique_archers':len(archers)},
            'diversity':{'images_by_profile':dict(profile_counts),'images_by_camera_view':dict(view_counts),'images_by_split':dict(split_counts)},
            'classes':rows,'empty_images':empty_images,'empty_image_count':len(empty_images),'manifest_links':links,'issues':issues,'warnings':warnings}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--classes', required=True, type=Path); parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--coco', required=True, nargs='+', type=Path); parser.add_argument('--min-instances', type=int, default=50)
    parser.add_argument('--min-images', type=int, default=20); parser.add_argument('--json-out', type=Path, default=Path('reports/dataset-coverage.json'))
    args = parser.parse_args(); report = build_report(args.classes, args.manifest, args.coco, args.min_instances, args.min_images)
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report['summary'], ensure_ascii=False, indent=2))
    return 1 if report['issues'] or report['manifest_links']['unmatched'] else 0

if __name__ == '__main__': raise SystemExit(main())