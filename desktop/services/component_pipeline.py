import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from desktop.services.component_catalog import DISPLAY_NAMES
from desktop.services.component_detector import configured_model_path
from desktop.services.local_ai import ROOT, run_model
from desktop.services.open_vocabulary_detector import (
    OpenVocabularyProposal, _match_class, build_component_prompt, save_proposal_overlay,
)
from desktop.services.cable_defect_detector import (
    configured_model_path as configured_defect_model_path, defect_display_name,
)


WIRE_PROMPT = "cut wire . damaged wire insulation . exposed conductor . burn mark . frayed wire ."


def _trained_yolo_classes(weights: Path) -> set[str] | None:
    # A custom checkpoint can share a directory with the bundled fuse pilot.
    provenance = weights.with_suffix(".provenance.json")
    if not provenance.is_file():
        provenance = weights.parent / "panel_components.provenance.json"
        if not provenance.is_file():
            return None
    try:
        payload = json.loads(provenance.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise RuntimeError("Cannot read component model metadata. Restore its provenance JSON.") from exc
    classes = payload.get("trained_classes") if isinstance(payload, dict) else None
    if not isinstance(classes, list) or not classes or not all(
        isinstance(label, str) and label in DISPLAY_NAMES for label in classes
    ):
        raise RuntimeError("Component model metadata has an invalid trained_classes list.")
    if "sha256" in payload:
        with weights.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != str(payload["sha256"]).lower():
            raise RuntimeError("Component weights and provenance do not match. Restore the matching pair.")
    return set(classes)


def _intersection_over_union(a: OpenVocabularyProposal, b: OpenVocabularyProposal) -> float:
    left = max(a.x1, b.x1)
    top = max(a.y1, b.y1)
    right = min(a.x2, b.x2)
    bottom = min(a.y2, b.y2)
    if right <= left or bottom <= top:
        return 0.0
    intersection = (right - left) * (bottom - top)
    area_a = max(0.0, a.x2 - a.x1) * max(0.0, a.y2 - a.y1)
    area_b = max(0.0, b.x2 - b.x1) * max(0.0, b.y2 - b.y1)
    union = area_a + area_b - intersection
    return intersection / union if union > 0 else 0.0


def _deduplicate_proposals(proposals: list[OpenVocabularyProposal]) -> list[OpenVocabularyProposal]:
    selected: list[OpenVocabularyProposal] = []
    for item in sorted(proposals, key=lambda row: row.confidence, reverse=True):
        if any(
            item.class_name == kept.class_name
            and _intersection_over_union(item, kept) >= 0.55
            for kept in selected
        ):
            continue
        selected.append(item)
    return sorted(selected, key=lambda row: row.confidence, reverse=True)


@dataclass(frozen=True)
class BreakerConflict:
    """A review region, with no single predicted type or combined score."""
    x1: float
    y1: float
    x2: float
    y2: float
    predicted_phrase: str
    breaker_candidates: tuple[OpenVocabularyProposal, ...]
    class_name: str = "unknown_component"
    display_name: str = "Check breaker type"
    review_required: bool = True
    confidence = None

    def to_dict(self):
        return asdict(self)


def _group_breaker_conflicts(proposals):
    """Group only near-identical YOLO boxes after filtering and same-class NMS."""
    breaker_types = {"mcb", "mccb", "rcbo", "rcd"}
    groups = []
    for item in proposals:
        if item.class_name in breaker_types:
            # Require pairwise agreement so a broad box cannot join adjacent devices.
            for group in groups:
                if group[0].class_name in breaker_types and all(
                    item.class_name != other.class_name
                    and _intersection_over_union(item, other) >= 0.80
                    for other in group
                ):
                    group.append(item)
                    break
            else:
                groups.append([item])
        else:
            groups.append([item])

    result = []
    for group in groups:
        if len(group) == 1:
            result.append(group[0])
            continue
        scores = " / ".join(f"{p.class_name.upper()} {p.confidence:.0%}" for p in group)
        result.append(BreakerConflict(
            min(p.x1 for p in group), min(p.y1 for p in group),
            max(p.x2 for p in group), max(p.y2 for p in group),
            scores, tuple(group),
        ))
    return result


def panel_weights():
    # Never load a checkpoint from the current working directory of an installed app.
    import os
    if os.getenv("PANEL_GUARD_YOLO_MODEL"):
        return configured_model_path().resolve()
    return ROOT.parent / "models" / "panel_components.pt"


def _compare_mirrors(proposals, reflected):
    # One-to-one matches in original coordinates. Do not inflate scores by
    # choosing the better view or transfer a score between adjacent devices.
    remaining = list(reflected)
    for item in proposals:
        candidates = [r for r in remaining if r.class_name == item.class_name]
        match = max(candidates, key=lambda r: _intersection_over_union(item, r), default=None)
        if match is None or _intersection_over_union(item, match) < 0.55:
            item.predicted_phrase += " · Mirror check unmatched"
            continue
        remaining.remove(match)
        item.predicted_phrase += f" · Mirror score {match.confidence:.0%}"
        if abs(item.confidence - match.confidence) >= 0.15:
            item.predicted_phrase += " · View-sensitive"


def scan_components(
    image_path: str | Path,
    output_dir: str | Path,
    *,
    engine="grounding",
    wire_review=False,
    confidence_threshold=0.35,
):
    """Return component and visible damage candidates for human review."""
    image = Path(image_path)
    if not image.is_file():
        raise FileNotFoundError(f"Image not found: {image}")
    request = {"path": str(image.resolve())}
    trained = None
    if engine == "yolo":
        weights = panel_weights()
        if not weights.is_file():
            raise FileNotFoundError(f"Trained panel YOLO weights missing at {weights}")
        trained = _trained_yolo_classes(weights)
        if wire_review:
            raise RuntimeError(
                "Defect detection is unavailable: the bundled pilot model is trained "
                "for fuse candidates only. It does not contain validated "
                "cut-wire, damaged-insulation, exposed-conductor or burn-mark classes."
            )
        request["weights"] = str(weights)
        request["confidence_threshold"] = confidence_threshold
        request["image_size"] = 352
        request["mirror"] = trained == {"fuse"}
        detector = "Panel YOLO"
    elif engine == "grounding":
        request.update(confidence_threshold=confidence_threshold, prompt=build_component_prompt(), wire_prompt=WIRE_PROMPT)
        detector = "Grounding DINO"
    else:
        raise ValueError("Unknown panel detector")
    proposals = []
    reflected = []
    for phrase, score, box, *origin in run_model(engine, request):
        if score < confidence_threshold:
            continue
        label = phrase if engine == "yolo" else _match_class(phrase)
        if engine == "yolo":
            if trained is not None and label not in trained:
                continue
        target = reflected if origin == ["mirror"] else proposals
        target.append(OpenVocabularyProposal(
            phrase, label, DISPLAY_NAMES.get(label, phrase), score, *box
        ))
    proposals = _deduplicate_proposals(proposals)
    if request.get("mirror"):
        _compare_mirrors(proposals, reflected)
    if engine == "yolo":
        proposals = _group_breaker_conflicts(proposals)
    overlay = save_proposal_overlay(image, proposals, output_dir, filename_suffix="component_review")
    return proposals, overlay, detector


def scan_defects(
    image_path: str | Path,
    output_dir: str | Path,
    *,
    confidence_threshold=0.35,
):
    image = Path(image_path)
    if not image.is_file():
        raise FileNotFoundError(f"Image not found: {image}")
    request = {
        "path": str(image.resolve()),
        "confidence_threshold": confidence_threshold,
        "image_size": 640,
        "detail": True,
    }
    defect_weights = configured_defect_model_path()
    if not defect_weights.is_file():
        raise FileNotFoundError(
            f"Validated cable-defect checkpoint missing at {defect_weights}. "
            "Defect detection is unavailable."
        )
    request["weights"] = str(defect_weights)
    proposals = []
    for phrase, score, box in run_model("defects", request):
        proposals.append(OpenVocabularyProposal(
            phrase,
            phrase,
            defect_display_name(phrase),
            score,
            *box,
        ))
    proposals = _deduplicate_proposals(proposals)
    overlay = save_proposal_overlay(
        image,
        proposals,
        output_dir,
        filename_suffix="defect_review",
    )
    title = "Cable Defect YOLO"
    if defect_weights.name.lower() == "cable_pilot.pt":
        title += " (experimental close-ups only)"
    return proposals, overlay, title
