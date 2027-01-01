# Local AI in the Windows build

The complete Windows installer includes Tesseract with English data, Grounding DINO Tiny and Qwen3-VL 2B Instruct. Extract the entire installer artifact to one folder before running Setup. The model files alone total about 4.95 GB. Allow space for both the extracted installer and the installed application. CPU inference can be slow and Qwen needs several GB of available RAM.

Open Settings after launch. The app tests OCR and runs a small local image through each model. You can browse existing inspections during startup. Each tool becomes available after its check passes and a photograph is selected. Use Refresh status to retry. A failed test shows details in Settings. Repair an incomplete installation using the entire installer bundle.

## Demonstration

1. Import a clear photo of a de-energized training panel or use an existing photograph.
2. Open Photo preview / OCR, select a photo and read the labels.
3. Choose any tool directly. Reference comparison uses a CSV or Excel list. A reference photograph is for manual review. Components draws candidate boxes. Visual AI describes visible evidence. Quality review records decisions.
4. Open PDF report and export the results. Confirm the saved report opens.

The inference workers are private to the app. They do not use a server, credentials or internet access. They exit after each job to release RAM. An image probe verifies that a model can run. It cannot validate classification accuracy or electrical safety. YOLO is deferred.

## Developers

The Windows source launcher stages the private runtime under `ai-runtime` on first run. Internet access is needed for setup. The release builder uses the same staging script. Model revisions are pinned in `scripts/stage_ai.py`. The model cards are [Grounding DINO](https://huggingface.co/IDEA-Research/grounding-dino-tiny) and [Qwen3-VL](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct). Review their terms and all bundled dependency licenses before redistribution.

## Check a Windows source checkout

Run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\check_ai_setup.ps1` from the project folder. The script checks local files without installing anything. It looks for the private worker, Grounding DINO and Qwen under ai-runtime, and reports the component and cable checkpoints separately. A file being present does not prove the model runs. Check Settings for inference status.

`START_PANEL_GUARD.bat` first tries an existing .venv311, then .venv. It uses Python 3.11 or newer and stores the requirements stamp in the selected environment. If neither environment exists, setup prefers Python 3.11 when the Windows launcher lists it. First setup or changed dependencies may require downloads.
