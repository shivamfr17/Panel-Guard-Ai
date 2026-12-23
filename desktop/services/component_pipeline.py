from pathlib import Path

from desktop.services.component_catalog import DISPLAY_NAMES
from desktop.services.component_detector import configured_model_path
from desktop.services.local_ai import ROOT, run_model
from desktop.services.open_vocabulary_detector import (
    OpenVocabularyProposal, _match_class, build_component_prompt, save_proposal_overlay,
)


WIRE_PROMPT = "cut wire . damaged wire insulation . exposed conductor . burn mark . frayed wire ."


def panel_weights():
    # Never load a checkpoint from the current working directory of an installed app.
    import os
    if os.getenv("PANEL_GUARD_YOLO_MODEL"):
        return configured_model_path().resolve()
    return ROOT.parent / "models" / "panel_components.pt"


def scan_components(image_path: str | Path, output_dir: str | Path, *, engine="grounding", wire_review=False):
    """Return component and visible damage candidates for human review."""
    image = Path(image_path)
    if not image.is_file():
        raise FileNotFoundError(f"Image not found: {image}")
    request = {"path": str(image.resolve())}
    if engine == "yolo":
        weights = panel_weights()
        if not weights.is_file():
            raise FileNotFoundError(f"Trained panel YOLO weights missing at {weights}")
        if wire_review:
            raise RuntimeError(
                "Defect detection is unavailable: the bundled pilot model is trained "
                "for MCB and fuse candidates only. It does not contain validated "
                "cut-wire, damaged-insulation, exposed-conductor or burn-mark classes."
            )
        request["weights"] = str(weights)
        detector = "Panel YOLO"
    elif engine == "grounding":
        request.update(prompt=build_component_prompt(), wire_prompt=WIRE_PROMPT)
        detector = "Grounding DINO"
    else:
        raise ValueError("Unknown panel detector")
    proposals = []
    for phrase, score, box in run_model(engine, request):
        label = phrase if engine == "yolo" else _match_class(phrase)
        proposals.append(OpenVocabularyProposal(
            phrase, label, DISPLAY_NAMES.get(label, phrase), score, *box
        ))
    overlay = save_proposal_overlay(image, proposals, output_dir, filename_suffix="component_review")
    return proposals, overlay, detector
