#!/usr/bin/env python3
"""Combine existing dataset audit JSON reports without modifying source data."""
import argparse
import json
from pathlib import Path


def _load(path, label):
    if path is None:
        return None
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{label} report must contain a JSON object")
    return data


def build_summary(readiness=None, annotation_quality=None, frame_quality=None,
                  reconciliation=None, split_duplicates=None, split_leakage=None, checklist=None):
    blockers, warnings, metrics, sources = [], [], {}, {}

    if readiness is not None:
        sources["readiness"] = True
        summary = readiness.get("summary", {})
        metrics["training_readiness"] = {
            "status": readiness.get("status"), "images": summary.get("images", 0),
            "annotations": summary.get("annotations", 0),
            "configured_classes": summary.get("configured_classes", 0),
        }
        for issue in readiness.get("issues", []):
            if not isinstance(issue, dict):
                continue
            item = {"source": "readiness", "code": issue.get("code", "readiness_issue"),
                    "message": issue.get("message", "Readiness issue")}
            if issue.get("level") == "BLOCKER":
                blockers.append(item)
            elif issue.get("level") == "WARNING":
                warnings.append(item)
        if readiness.get("status") == "BLOCKED" and not any(x["source"] == "readiness" for x in blockers):
            blockers.append({"source": "readiness", "code": "readiness_blocked",
                             "message": "Training readiness report is BLOCKED."})
    else:
        warnings.append({"source": "readiness", "code": "report_not_supplied",
                         "message": "Training readiness report was not supplied; readiness is unverified."})

    if annotation_quality is not None:
        sources["annotation_quality"] = True
        metrics["annotation_quality"] = {
            "images": annotation_quality.get("image_count", 0),
            "annotations": annotation_quality.get("annotation_count", 0),
            "unannotated_images": annotation_quality.get("unannotated_image_count", 0),
            "warning_counts": annotation_quality.get("warning_counts", {}),
        }
        count = annotation_quality.get("unannotated_image_count", 0)
        if count:
            warnings.append({"source": "annotation_quality", "code": "unannotated_images",
                             "message": f"{count} images have no annotations; confirm whether intentional."})
        for kind, number in annotation_quality.get("warning_counts", {}).items():
            if number:
                warnings.append({"source": "annotation_quality", "code": kind,
                                 "message": f"{number} annotation geometry warning(s) require review."})

    if frame_quality is not None:
        sources["frame_quality"] = True
        frames = frame_quality.get("frames", [])
        flagged = sum(any(flag != "visual_review_required" for flag in row.get("flags", []))
                      for row in frames if isinstance(row, dict))
        audited = frame_quality.get("frames_audited", len(frames))
        metrics["frame_quality"] = {
            "frames_audited": audited,
            "near_duplicate_pairs": frame_quality.get("near_duplicate_pairs", 0),
            "frames_with_automated_flags": flagged,
        }
        if flagged:
            warnings.append({"source": "frame_quality", "code": "frame_quality_flags",
                             "message": f"{flagged} frames have blur or exposure flags."})
        if audited:
            warnings.append({"source": "frame_quality", "code": "human_visual_review_required",
                             "message": "Automated frame metrics do not replace expert visual inspection."})

    if reconciliation is not None:
        sources["reconciliation"] = True
        unmatched, orphaned = reconciliation.get("unmatched_rows", 0), reconciliation.get("orphan_coco_images", 0)
        metrics["manifest_reconciliation"] = {
            "manifest_rows": reconciliation.get("manifest_rows", 0),
            "matched_rows": reconciliation.get("matched_rows", 0),
            "unmatched_rows": unmatched, "orphan_coco_images": orphaned,
        }
        if unmatched or orphaned:
            blockers.append({"source": "reconciliation", "code": "manifest_coco_mismatch",
                             "message": f"Reconciliation has {unmatched} unmatched row(s) and {orphaned} orphan image(s)."})

    if split_duplicates is not None:
        sources["split_duplicates"] = True
        exact = split_duplicates.get("exact_cross_split_pairs", 0)
        perceptual = split_duplicates.get("perceptual_cross_split_candidates", 0)
        metrics["split_duplicates"] = {"exact_cross_split_pairs": exact,
                                       "perceptual_candidates": perceptual}
        if exact:
            blockers.append({"source": "split_duplicates", "code": "exact_cross_split_duplicates",
                             "message": f"{exact} exact duplicate pair(s) cross dataset splits."})
        if perceptual:
            warnings.append({"source": "split_duplicates", "code": "perceptual_duplicate_candidates",
                             "message": f"{perceptual} perceptual duplicate candidate(s) need manual review."})

    if split_leakage is not None:
        sources["split_leakage"] = True
        leaked_groups = split_leakage.get("leaked_groups", {})
        leaked_total = split_leakage.get("total_leaked_groups",
                                          sum(len(groups) for groups in leaked_groups.values()
                                              if isinstance(groups, dict)))
        metrics["split_leakage"] = {
            "groups": split_leakage.get("groups", {}),
            "total_leaked_groups": leaked_total,
        }
        if leaked_total:
            blockers.append({"source": "split_leakage", "code": "video_session_split_leakage",
                             "message": f"{leaked_total} video/session group(s) cross dataset splits."})
    else:
        warnings.append({"source": "split_leakage", "code": "report_not_supplied",
                         "message": "Video/session leakage report was not supplied; split isolation is unverified."})

    if checklist is not None:
        sources["checklist"] = True
        count = checklist.get("issue_count", len(checklist.get("issues", [])))
        metrics["component_checklist"] = {
            "frames": checklist.get("frame_count", 0), "rows": checklist.get("checklist_rows", 0),
            "issues": count, "status_counts": checklist.get("status_counts", {}),
        }
        if count:
            blockers.append({"source": "checklist", "code": "checklist_validation_issues",
                             "message": f"Checklist validation reports {count} issue(s)."})

    status = "BLOCKED" if blockers else ("READY_WITH_WARNINGS" if warnings else "READY")
    return {
        "schema_version": "1.0.0", "status": status, "ready": not blockers,
        "summary": {"blockers": len(blockers), "warnings": len(warnings),
                    "reports_supplied": len(sources)},
        "metrics": metrics, "sources": sources, "issues": blockers + warnings,
        "limitations": [
            "This report combines supplied JSON reports; it does not rerun their validators.",
            "Omitted optional reports are unverified, not treated as passed.",
            "READY means supplied automated gates reported no blockers; it does not certify visual label correctness, representativeness or model performance.",
            "Frame-quality thresholds and perceptual duplicate candidates require expert review.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("readiness", "annotation-quality", "frame-quality",
                   "reconciliation", "split-duplicates", "split-leakage", "checklist"):
        parser.add_argument("--" + option, type=Path)
    parser.add_argument("--json-out", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = build_summary(
            _load(args.readiness, "readiness"),
            _load(args.annotation_quality, "annotation-quality"),
            _load(args.frame_quality, "frame-quality"),
            _load(args.reconciliation, "reconciliation"),
            _load(args.split_duplicates, "split-duplicates"),
            _load(args.split_leakage, "split-leakage"),
            _load(args.checklist, "checklist"),
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    print(json.dumps({"status": report["status"], "summary": report["summary"]},
                     ensure_ascii=False))
    return 1 if not report["ready"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
