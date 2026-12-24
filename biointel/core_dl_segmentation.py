"""Optional deep-learning segmentation and external image-tool adapters.

External packages are never silently installed. Cellpose is launched through its
CLI; StarDist is exposed as a reproducible Python script using its public API.
QuPath and Fiji scripts are generated for review and execution by the user.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

IMAGE_EXTENSIONS = {".tif", ".tiff", ".png", ".jpg", ".jpeg", ".bmp"}


def discover_tools() -> dict:
    return {name: shutil.which(name) for name in ("cellpose", "qupath", "ImageJ", "imagej", "fiji")}


def list_images(paths) -> list[str]:
    found = []
    for item in paths:
        p = Path(item)
        if p.is_dir():
            found.extend(str(x) for x in sorted(p.rglob("*")) if x.is_file() and x.suffix.lower() in IMAGE_EXTENSIONS)
        elif p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS:
            found.append(str(p))
        else:
            raise ValueError(f"Not a supported image or directory: {item}")
    # Stable de-duplication
    return list(dict.fromkeys(found))


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def cellpose_command(image_paths, output_dir: str, model: str = "cyto3",
                     diameter: float = 0, channel: int = 0,
                     executable: str = "cellpose") -> list[str]:
    inputs = [Path(x) for x in image_paths]
    images = list_images(image_paths)
    if not images:
        raise ValueError("No supported images were found")
    if not model.strip():
        raise ValueError("Cellpose model name is required")
    if diameter < 0 or channel < 0:
        raise ValueError("Diameter and channel must be non-negative")
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    if len(inputs) == 1 and inputs[0].is_dir():
        input_args = ["--dir", str(inputs[0])]
    elif len(images) == 1:
        input_args = ["--image_path", images[0]]
    else:
        raise ValueError("Pass one input directory or one image per Cellpose run")
    return [executable, *input_args, "--pretrained_model", model,
            "--diameter", str(float(diameter)), "--chan", str(int(channel)),
            "--chan2", "0", "--save_tif", "--savedir", str(out)]


def run_command(command: list[str], timeout: int | None = None) -> dict:
    if not command or not isinstance(command, list):
        raise ValueError("Command must be a non-empty argument list")
    completed = subprocess.run(command, capture_output=True, text=True,
                               timeout=timeout, check=False)
    return {"returncode": completed.returncode, "stdout": completed.stdout,
            "stderr": completed.stderr, "command": command}


def stardist_batch_script(input_dir: str, output_dir: str,
                          model_name: str = "2D_versatile_fluo") -> str:
    """Return a standalone StarDist2D batch script; requires user Python env."""
    src = Path(input_dir).resolve()
    dst = Path(output_dir).resolve()
    return f'''# BIOINTELLIGENCE StarDist batch adapter (review before execution)\nfrom pathlib import Path\nimport numpy as np\nimport tifffile\nfrom stardist.models import StarDist2D\nfrom csbdeep.utils import normalize\n\nINPUT = Path(r"{src}")\nOUTPUT = Path(r"{dst}")\nMODEL = {model_name!r}\nOUTPUT.mkdir(parents=True, exist_ok=True)\nmodel = StarDist2D.from_pretrained(MODEL)\nfor path in sorted(INPUT.rglob("*")):\n    if path.suffix.lower() not in {{".tif", ".tiff", ".png", ".jpg", ".jpeg"}}:\n        continue\n    image = tifffile.imread(path) if path.suffix.lower() in {{".tif", ".tiff"}} else __import__("imageio.v3", fromlist=["imread"]).imread(path)\n    if image.ndim == 3 and image.shape[-1] in (3, 4):\n        image = image[..., 0]\n    labels, details = model.predict_instances(normalize(image))\n    tifffile.imwrite(OUTPUT / f"{{path.stem}}_stardist_labels.tif", labels.astype(np.uint32))\n    print(path.name, int(labels.max()))\n'''


def qupath_measurement_script() -> str:
    """Groovy script exporting measurements for detections in an open QuPath image."""
    return '''// BIOINTELLIGENCE QuPath interoperability: export existing detection measurements.
// Open the target image/project in QuPath, then run this script in its Script Editor.
import qupath.lib.gui.scripting.QPEx
import qupath.lib.objects.PathCellObject
import qupath.lib.objects.PathDetectionObject

def imageData = QPEx.getCurrentImageData()
if (imageData == null) throw new IllegalStateException("Open an image first")
def hierarchy = imageData.getHierarchy()
def detections = hierarchy.getDetectionObjects()
def output = buildFilePath(PROJECT_BASE_DIR, "biointelligence_qupath_measurements.tsv")
if (output == null) throw new IllegalStateException("Save the QuPath project first")
QPEx.saveDetectionMeasurements(output)
print "Exported ${detections.size()} detections to ${output}"
'''


def fiji_batch_macro(input_dir: str, output_dir: str, threshold: str = "Otsu",
                     min_size: float = 20.0) -> str:
    src = str(Path(input_dir).resolve()).replace("\\", "/")
    dst = str(Path(output_dir).resolve()).replace("\\", "/")
    if threshold not in {"Otsu", "Default", "Triangle", "Li", "Yen"}:
        raise ValueError("Unsupported Fiji auto-threshold method")
    if min_size < 0:
        raise ValueError("Minimum size must be non-negative")
    return f'''// BIOINTELLIGENCE Fiji batch macro. Validate channel, threshold and size settings first.
input = "{src}/";
output = "{dst}/";
File.makeDirectory(output);
list = getFileList(input);
setBatchMode(true);
for (i=0; i<list.length; i++) {{
    name = list[i];
    if (!(endsWith(name, ".tif") || endsWith(name, ".tiff") || endsWith(name, ".png"))) continue;
    open(input + name);
    run("8-bit");
    setAutoThreshold("{threshold} dark");
    run("Convert to Mask");
    run("Analyze Particles...", "size={min_size}-Infinity show=Nothing display summarize");
    saveAs("Tiff", output + name + "_mask.tif");
    close();
}}
if (isOpen("Results")) saveAs("Results", output + "particle_results.csv");
setBatchMode(false);
'''


def write_text(path: str, content: str) -> str:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return str(p)
