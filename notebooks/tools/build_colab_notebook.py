"""Build notebooks/Colab_Train_CyberSentinel.ipynb from notebooks 01–06.

The Colab notebook is the same pipeline as the six notebooks (same cells, same tested code), wrapped with:
Colab setup (Google Drive, repository clone, pinned library versions), dataset download, and a final export step
that packs model_artifacts/ for the Docker setup. Re-run this script after changing any of notebooks 01–06:

    python notebooks/tools/build_colab_notebook.py
"""

from __future__ import annotations

import json
from pathlib import Path

NOTEBOOKS = Path(__file__).resolve().parents[1]
OUTPUT = NOTEBOOKS / "Colab_Train_CyberSentinel.ipynb"
STEPS = [
    ("01_data_exploration.ipynb", "Step 1 — Data exploration and audit"),
    ("02_preprocessing.ipynb", "Step 2 — Cleaning, missing values, splitting and preprocessing"),
    ("03_supervised_learning.ipynb", "Step 3 — Supervised models (Random Forest, XGBoost, …)"),
    ("04_unsupervised_learning.ipynb", "Step 4 — Anomaly detection (Isolation Forest)"),
    ("05_semi_supervised_learning.ipynb", "Step 5 — Semi-supervised experiments"),
    ("06_model_evaluation.ipynb", "Step 6 — Final test evaluation and model export"),
]


def md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)}


def code(text: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": text.strip("\n").splitlines(keepends=True),
    }


INTRO = md(r'''
# CyberSentinel — train the models in Google Colab

This one notebook runs the whole training pipeline and saves models the CyberSentinel app (Docker or local) can load:

1. **Setup** — mounts Google Drive, downloads the CyberSentinel code from GitHub, installs the exact library
   versions the app uses (the app refuses models built with other scikit-learn / XGBoost versions).
2. **Dataset download** — CIC-IDS2017 or UNSW-NB15, directly from Kaggle (or files you put on Drive yourself).
3. **Steps 1–6** — data audit; cleaning (missing and infinite values, duplicates, invalid rows); leakage-free
   train/validation/test split; preprocessing (median imputation for missing values, log transform, scaling,
   one-hot encoding); Random Forest / XGBoost / Logistic Regression / Linear SVM; Isolation Forest anomaly detector;
   semi-supervised label-budget experiments; final evaluation on the untouched test split; export.
4. **Download the models** — a zip of `model_artifacts/` to copy into the CyberSentinel folder.

**How to run:** `Runtime → Run all`. The first run installs libraries and **restarts the runtime once by itself** —
then choose `Runtime → Run all` again. A CPU runtime is enough (High-RAM is recommended for CIC-IDS2017).
Everything is saved under `MyDrive/CyberSentinel/`, so a disconnect does not lose finished steps.

Run the notebook once per dataset: set `DATASET` in the configuration cell to `"unsw_nb15"` (smaller, faster) or
`"cicids2017"`. Both runs write into the same `model_artifacts` folder.

> Metrics printed here are measured on the dataset's own test split. They describe that dataset only and are not
> a guarantee of performance on other networks.
''')

SETUP_MD = md("## 0. Setup — Google Drive, code and library versions")

SETUP = code(r'''
import os
import subprocess
import sys
from pathlib import Path

REPO_URL = "https://github.com/Khizer45/CyberSentinel.git"
REPO_BRANCH = "main"

try:
    from google.colab import drive

    IN_COLAB = True
except ImportError:
    IN_COLAB = False

if IN_COLAB:
    drive.mount("/content/drive")
    REPO_DIR = Path("/content/CyberSentinel")
    if not REPO_DIR.exists():
        subprocess.run(["git", "clone", "--depth", "1", "-b", REPO_BRANCH, REPO_URL, str(REPO_DIR)], check=True)
    else:
        subprocess.run(["git", "-C", str(REPO_DIR), "pull", "--ff-only"], check=False)
else:
    # Outside Colab (e.g. local Jupyter): use the repository this notebook lives in.
    REPO_DIR = Path.cwd().resolve()
    while not (REPO_DIR / "backend" / "app" / "ml").is_dir():
        if REPO_DIR.parent == REPO_DIR:
            raise RuntimeError("Open this notebook from inside the CyberSentinel repository.")
        REPO_DIR = REPO_DIR.parent

os.chdir(REPO_DIR / "notebooks")
print("Python", sys.version.split()[0], "| code:", REPO_DIR)
if sys.version_info < (3, 12):
    raise RuntimeError("Python 3.12 or newer is required (the pinned numpy/XGBoost versions need it).")
''')

PINS = code(r'''
# The app checks the scikit-learn / XGBoost / numpy versions recorded in every model; install exactly the same pins.
import importlib.metadata as md
import re

PINNED = {}
for line in (REPO_DIR / "backend" / "requirements-ml.txt").read_text().splitlines():
    match = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s#;]+)", line.strip())
    if match:
        PINNED[match.group(1).lower()] = match.group(2)

def installed(name):
    try:
        return md.version(name)
    except md.PackageNotFoundError:
        return None

mismatch = {name: (installed(name), version) for name, version in PINNED.items() if installed(name) != version}
if mismatch:
    print("Installing the pinned versions:", {k: v[1] for k, v in mismatch.items()})
    if not IN_COLAB:
        raise RuntimeError(f"Install backend/requirements-ml.txt first (pip install -r backend/requirements-ml.txt): {mismatch}")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                    "-r", str(REPO_DIR / "backend" / "requirements-ml.txt"),
                    "-c", str(REPO_DIR / "backend" / "constraints.txt")], check=True)
    print("\nLibraries installed. The runtime restarts now — then choose Runtime → Run all again.")
    os.kill(os.getpid(), 9)
else:
    print("Library versions match the app:", ", ".join(f"{k} {v}" for k, v in sorted(PINNED.items())))
''')

CONFIG_MD = md(r'''
## 1. Configuration

Change `DATASET` and, if you like, the options below. Paths are on your Google Drive.
''')

CONFIG = code(r'''
# ============================== CONFIGURATION ==============================
DATASET = os.environ.get("CS_DATASET_FAMILY", "unsw_nb15")   # "unsw_nb15" or "cicids2017"
MODEL_VERSION = os.environ.get("CS_MODEL_VERSION", "1.0.0")  # bump it when you retrain (1.0.1, 1.1.0, …)

DRIVE_ROOT = Path(os.environ.get("CS_DRIVE_ROOT", "/content/drive/MyDrive/CyberSentinel"))
RAW_DIR = Path(os.environ.get("CS_RAW_DIR", DRIVE_ROOT / "data" / "raw" / DATASET))
MODEL_DIR = Path(os.environ.get("CS_MODEL_DIR", DRIVE_ROOT / "model_artifacts"))   # copy this folder to the app

OPTIONS = {
    "CS_CALIBRATE": "1",              # calibrated probabilities (the app then shows a probability, not only a score)
    "CS_EXPORT_BINARY": "1",          # also export the benign/malicious (binary) model
    "CS_EXPORT_SEMI": "0",            # "1" = also export a semi-supervised Label Spreading model
    "CS_MAX_ROWS_PER_FILE": "",       # e.g. "300000" if Colab runs out of memory (quick runs only)
    "CS_DROP_SHORTCUT_FEATURES": "0", # "1" = drop the schema's shortcut-feature candidates
    "CS_RANDOM_SEED": "42",
    "CS_N_JOBS": "-1",
}
# ==========================================================================

os.environ.update({
    "CS_DATASET_FAMILY": DATASET,
    "CS_MODEL_VERSION": MODEL_VERSION,
    "CS_RAW_DIR": str(RAW_DIR),
    "CS_PROCESSED_DIR": os.environ.get("CS_PROCESSED_DIR", str(DRIVE_ROOT / "data" / "processed" / DATASET)),
    "CS_REPORTS_DIR": os.environ.get("CS_REPORTS_DIR", str(DRIVE_ROOT / "reports" / DATASET)),
    "CS_MODEL_DIR": str(MODEL_DIR),
    "MPLBACKEND": os.environ.get("MPLBACKEND", "module://matplotlib_inline.backend_inline"),
})
for key, value in OPTIONS.items():
    os.environ.setdefault(key, value)
for path in (RAW_DIR, MODEL_DIR):
    path.mkdir(parents=True, exist_ok=True)
print("Dataset:", DATASET, "| raw data:", RAW_DIR, "| models:", MODEL_DIR)
''')

DOWNLOAD_MD = md(r'''
## 2. Download the dataset

The cell downloads the dataset automatically and puts the files where the pipeline expects them. For CIC-IDS2017 it
first tries the official direct link (no account); otherwise, and for UNSW-NB15, it uses the **Kaggle API**, which needs
an API token: on kaggle.com open *Settings → API → Create New Token*, which downloads `kaggle.json`; upload it when the
cell asks (or store `KAGGLE_USERNAME` and `KAGGLE_KEY` in Colab *Secrets*).

| Dataset | Sources tried, in order | Files the pipeline needs in `RAW_DIR` |
|---|---|---|
| UNSW-NB15 | Kaggle `mrwellsdavid/unsw-nb15` | `UNSW_NB15_training-set.csv`, `UNSW_NB15_testing-set.csv` |
| CIC-IDS2017 | official `MachineLearningCSV.zip`, then Kaggle `chethuhn/network-intrusion-dataset`, `cicdataset/cicids2017` | the 8 `*.pcap_ISCX.csv` day files (MachineLearningCVE) |

**If a download fails:** download the files yourself (UNSW-NB15: https://research.unsw.edu.au/projects/unsw-nb15-dataset ;
CIC-IDS2017: https://www.unb.ca/cic/datasets/ids-2017.html , `MachineLearningCSV.zip`), put them in the `RAW_DIR`
folder shown above on your Google Drive, and run the cell again — it skips the download when the files are there.
''')

DOWNLOAD = code(r'''
import shutil

# Direct links tried first (no account needed), then Kaggle.
DIRECT_URLS = {
    "unsw_nb15": [],
    "cicids2017": ["http://cicresearch.ca/CICDataset/CIC-IDS-2017/Dataset/CIC-IDS-2017/CSVs/MachineLearningCSV.zip"],
}
KAGGLE_SOURCES = {
    "unsw_nb15": ["mrwellsdavid/unsw-nb15"],
    "cicids2017": ["chethuhn/network-intrusion-dataset", "cicdataset/cicids2017"],
}
UNSW_FILES = ["UNSW_NB15_training-set.csv", "UNSW_NB15_testing-set.csv"]

def dataset_ready():
    if DATASET == "unsw_nb15":
        return all((RAW_DIR / name).is_file() for name in UNSW_FILES)
    return any(RAW_DIR.glob("*.csv"))

def collect(download_dir):
    """Copy the files the pipeline needs from wherever the archive put them into RAW_DIR."""
    if DATASET == "unsw_nb15":
        for name in UNSW_FILES:
            found = [p for p in download_dir.rglob("*") if p.name.lower() == name.lower()]
            if found:
                shutil.copy2(found[0], RAW_DIR / name)
    else:
        for path in download_dir.rglob("*.pcap_ISCX.csv"):
            shutil.copy2(path, RAW_DIR / path.name)

def ensure_kaggle_credentials():
    if (Path.home() / ".kaggle" / "kaggle.json").exists() or os.environ.get("KAGGLE_KEY"):
        return
    if IN_COLAB:
        try:
            from google.colab import userdata
            os.environ["KAGGLE_USERNAME"] = userdata.get("KAGGLE_USERNAME")
            os.environ["KAGGLE_KEY"] = userdata.get("KAGGLE_KEY")
            return
        except Exception:
            pass
        from google.colab import files
        print("Upload kaggle.json (kaggle.com → Settings → API → Create New Token)")
        uploaded = files.upload()
        (Path.home() / ".kaggle").mkdir(exist_ok=True)
        (Path.home() / ".kaggle" / "kaggle.json").write_bytes(uploaded["kaggle.json"])
        os.chmod(Path.home() / ".kaggle" / "kaggle.json", 0o600)

def try_direct_links():
    import urllib.request
    import zipfile
    for url in DIRECT_URLS[DATASET]:
        target = Path("/content/direct_download") if IN_COLAB else RAW_DIR.parent / "_direct_download"
        target.mkdir(parents=True, exist_ok=True)
        archive = target / url.rsplit("/", 1)[-1]
        try:
            print("Downloading", url, "…")
            urllib.request.urlretrieve(url, archive)
            with zipfile.ZipFile(archive) as zf:
                zf.extractall(target)
            collect(target)
        except Exception as exc:
            print("Direct download failed:", exc)
        if dataset_ready():
            return

if dataset_ready():
    print("Dataset files already present in", RAW_DIR)
else:
    try_direct_links()
if not dataset_ready():
    ensure_kaggle_credentials()
    if shutil.which("kaggle") is None:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "kaggle"], check=True)
    kaggle_cmd = shutil.which("kaggle") or str(Path(sys.executable).parent / "kaggle")
    for slug in KAGGLE_SOURCES[DATASET]:
        download_dir = Path("/content/kaggle_download") / slug.replace("/", "__")
        download_dir.mkdir(parents=True, exist_ok=True)
        print("Downloading", slug, "…")
        result = subprocess.run([kaggle_cmd, "datasets", "download", "-d", slug, "-p", str(download_dir), "--unzip"],
                                capture_output=True, text=True)
        print(result.stdout[-500:] or result.stderr[-500:])
        collect(download_dir)
        if dataset_ready():
            break

if not dataset_ready():
    raise FileNotFoundError(f"Dataset files not found in {RAW_DIR}. Put them there manually (see the table above) "
                            "and run this cell again.")
csv_files = sorted(p.name for p in RAW_DIR.glob("*.csv"))
print(len(csv_files), "CSV files in", RAW_DIR, ":", csv_files)
if DATASET == "cicids2017" and len(csv_files) < 8:
    print("WARNING: CIC-IDS2017 has 8 day files; fewer were found, so some attack types may be missing.")
''')

RESET_NOTE = (
    "%reset -f\n"
    "# Each step starts with a clean memory (big tables from the previous step are freed); settings stay in os.environ.\n"
    "import gc\n"
    "gc.collect();"
)

EXPORT_MD = md(r'''
## 7. Download the trained models and use them in the app

`model_artifacts/` on your Drive now holds the exported bundles, `registry.json` and the experiment records.
The cell below zips it to `MyDrive/CyberSentinel/model_artifacts.zip` (and offers a direct download in Colab).

**Using the models with Docker:**

1. Unzip it into the CyberSentinel folder on your computer so that `model_artifacts/registry.json` and
   `model_artifacts/bundles/…` are replaced (keep the folder name `model_artifacts`).
2. Register, check and approve each model (model names are printed below):

```
docker compose exec backend python -m app.cli models sync
docker compose exec backend python -m app.cli models verify <model-name> <version>
docker compose exec backend python -m app.cli models approve <model-name> <version>
```

3. In the dashboard: **Datasets → Upload** a CSV of the same dataset type, then **Analyze**.
''')

EXPORT = code(r'''
import json
import os
import shutil
from pathlib import Path

MODEL_DIR = Path(os.environ["CS_MODEL_DIR"])
registry = json.loads((MODEL_DIR / "registry.json").read_text())
print("Exported models:")
for entry in registry["bundles"]:
    print(f"  {entry['model_name']}  {entry['version']}")

archive = shutil.make_archive(str(MODEL_DIR.parent / "model_artifacts"), "zip", root_dir=MODEL_DIR.parent, base_dir=MODEL_DIR.name)
print("\nZip:", archive)
try:
    from google.colab import files

    files.download(archive)
except ImportError:
    pass
''')


def demote(cell: dict) -> dict:
    """Turn a step notebook's title (# 01 — …) into a sub-heading inside the combined notebook."""
    if cell["cell_type"] == "markdown" and cell["source"] and cell["source"][0].startswith("# "):
        cell = dict(cell)
        cell["source"] = ["### " + cell["source"][0][2:], *cell["source"][1:]]
    return cell


def build() -> dict:
    cells = [INTRO, SETUP_MD, SETUP, PINS, CONFIG_MD, CONFIG, DOWNLOAD_MD, DOWNLOAD]
    for number, (name, title) in enumerate(STEPS, start=3):
        source = json.loads((NOTEBOOKS / name).read_text())
        cells.append(md(f"## {number}. {title}\n\n*(Same code as `notebooks/{name}`.)*"))
        cells.append(code(RESET_NOTE))
        for cell in source["cells"]:
            cell = demote(cell)
            cell = {k: v for k, v in cell.items() if k != "id"}
            if cell["cell_type"] == "code":
                cell["outputs"], cell["execution_count"] = [], None
            cells.append(cell)
    cells += [EXPORT_MD, EXPORT]
    return {
        "cells": cells,
        "metadata": {
            "colab": {"provenance": [], "toc_visible": True},
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 4,
    }


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(build(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(NOTEBOOKS.parent)}")
