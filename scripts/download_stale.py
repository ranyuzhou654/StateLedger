"""Download the STALE dataset and the embedding model CUPMem expects."""
from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download

ROOT = Path(__file__).resolve().parents[1]


def main():
    path = hf_hub_download(
        "STALEproj/STALE", "T1_T2_400_FULL.json", repo_type="dataset",
        local_dir=ROOT / "data/raw/stale",
    )
    print("dataset:", path)
    # CUPMem's runner looks for the model at this fixed path.
    model_dir = snapshot_download(
        "sentence-transformers/all-MiniLM-L6-v2",
        local_dir=ROOT / "external/STALE/cup_mem/models/all-MiniLM-L6-v2",
        allow_patterns=["*.json", "*.txt", "model.safetensors"],
    )
    print("embedding model:", model_dir)


if __name__ == "__main__":
    main()
