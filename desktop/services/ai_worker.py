"""Standalone worker copied into the embedded Windows Python distribution."""
import base64
import io
import json
from pathlib import Path
import sys

if __name__ == "__main__" and Path(__file__).parent.name == "services":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import torch
from PIL import Image


@torch.inference_mode()
def infer(name, request):
    if name == "defects":
        from contextlib import redirect_stdout
        with redirect_stdout(sys.stderr):
            from desktop.services.cable_defect_detector import detect_cable_defects
            rows = detect_cable_defects(
                request["path"],
                request["weights"],
                confidence_threshold=float(request.get("confidence_threshold", 0.35)),
                image_size=int(request.get("image_size", 640)),
                **({"detail": True} if request.get("detail") else {}),
            )
        return [[r.class_name, r.confidence, [r.x1, r.y1, r.x2, r.y2]] for r in rows]
    if name == "yolo":
        from contextlib import redirect_stdout
        with redirect_stdout(sys.stderr):
            from desktop.services.component_detector import detect_components
            rows = detect_components(
                request["path"],
                request["weights"],
                confidence_threshold=float(request.get("confidence_threshold", 0.35)),
                image_size=int(request.get("image_size", 352)),
                **({"mirror": True} if request.get("mirror") else {}),
            )
        return [[r.class_name, r.confidence, [r.x1, r.y1, r.x2, r.y2]] +
                (["mirror"] if getattr(r, "mirrored", False) else []) for r in rows]
    # YOLO runs in a fresh process for every scan. Avoid importing the
    # separate text and vision models on the component and cable paths.
    from transformers import AutoProcessor
    folder = Path.cwd() / name
    processor = AutoProcessor.from_pretrained(folder, local_files_only=True)
    probe = request.get("probe", False)
    if name == "grounding":
        from transformers import AutoModelForZeroShotObjectDetection
        model = AutoModelForZeroShotObjectDetection.from_pretrained(
            folder, local_files_only=True, use_safetensors=True
        ).eval()
        if probe:
            image = Image.new("RGB", (96, 96))
        else:
            from desktop.services.image_store import load_oriented_rgb
            image = load_oriented_rgb(request["path"])
        # Keep enough feature locations for the detector's 900 object queries.
        # Inspection photos always use the model's original resize settings.
        options = {"size": {"shortest_edge": 256, "longest_edge": 256}} if probe else {}
        # Keep the wire search separate from the long catalog so the text
        # encoder never truncates the damage terms. Reuse one loaded model.
        prompts = [request.get("prompt", "wire .")]
        if request.get("wire_prompt"):
            prompts.append(request["wire_prompt"])
        predictions = []
        for prompt in prompts:
            inputs = processor(images=image, text=prompt, return_tensors="pt", **options)
            outputs = model(**inputs)
            rows = processor.post_process_grounded_object_detection(
                outputs, inputs.input_ids, threshold=float(request.get("confidence_threshold", 0.30)), text_threshold=0.25,
                target_sizes=[(image.height, image.width)]
            )[0]
            if probe:
                return True
            predictions.extend([phrase, score, box] for phrase, score, box in zip(
                rows["text_labels"], rows["scores"].tolist(), rows["boxes"].tolist()
            ))
        return predictions

    from transformers import Qwen3VLForConditionalGeneration
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        folder, local_files_only=True, use_safetensors=True, dtype="auto"
    ).eval()
    image = Image.new("RGB", (96, 96)) if probe else Image.open(
        io.BytesIO(base64.b64decode(request["image"]))
    ).convert("RGB")
    image.thumbnail((768, 768))
    messages = [
        {"role": "system", "content": [{"type": "text", "text": request.get("system", "Describe the photo.")}]},
        {"role": "user", "content": [{"type": "image"}, {"type": "text", "text": request.get("prompt", "Describe.")}]},
    ]
    prompt = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = processor(text=[prompt], images=[image], return_tensors="pt")
    output = model.generate(**inputs, max_new_tokens=1 if probe else 1200, do_sample=False)
    if probe:
        return True
    text = processor.decode(output[0, inputs.input_ids.shape[1]:], skip_special_tokens=True)
    return text.strip().removeprefix("```json").removesuffix("```").strip()


if __name__ == "__main__":
    result = infer(sys.argv[1], json.load(sys.stdin.buffer))
    print(json.dumps(result, allow_nan=False))
