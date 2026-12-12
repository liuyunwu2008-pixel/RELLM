"""Download pinned public MolT5 checkpoints for the rebuilt ChatMol service."""
import argparse
import os
import sys

from huggingface_hub import snapshot_download

CHECKPOINTS = [
    "laituan245/molt5-large-smiles2caption",
    "laituan245/molt5-large-caption2smiles",
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "models"))
    parser.add_argument("--endpoint", default="https://hf-mirror.com")
    args = parser.parse_args()
    os.environ.setdefault("HF_ENDPOINT", args.endpoint)
    failures = []
    for repo in CHECKPOINTS:
        target = os.path.join(args.root, repo.split("/")[-1])
        try:
            if os.path.isdir(target) and os.listdir(target):
                print(f"exists: {repo}", flush=True)
                continue
            snapshot_download(repo, local_dir=target, local_dir_use_symlinks=False, resume_download=True)
            print(f"downloaded: {repo}", flush=True)
        except Exception as error:
            failures.append(repo)
            print(f"FAILED: {repo}: {error}", flush=True)
    if failures:
        print(f"failed checkpoints: {failures}", flush=True)
        sys.exit(2)


if __name__ == "__main__":
    main()
