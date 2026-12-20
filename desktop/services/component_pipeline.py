from pathlib import Path

from desktop.services.component_catalog import DISPLAY_NAMES
from desktop.services.local_ai import run_model
from desktop.services.open_vocabulary_detector import (
    OpenVocabularyProposal, _match_class, build_component_prompt, save_proposal_overlay,
)


def scan_components(image_path: str | Path, output_dir: str | Path):
    """Return review candidates from the bundled Grounding DINO model."""
    image = Path(image_path)
    if not image.is_file():
        raise FileNotFoundError(f"Image not found: {image}")
    rows = run_model("grounding", {"path": str(image.resolve()), "prompt": build_component_prompt()})
    proposals = []
    for phrase, score, box in rows:
        label = _match_class(phrase)
        proposals.append(OpenVocabularyProposal(
            phrase, label, DISPLAY_NAMES.get(label, phrase), score, *box
        ))
    overlay = save_proposal_overlay(image, proposals, output_dir, filename_suffix="component_review")
    return proposals, overlay, "Grounding DINO"
