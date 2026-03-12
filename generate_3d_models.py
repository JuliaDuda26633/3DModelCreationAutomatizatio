#!/usr/bin/env python3
"""
3D Model Generation Automation

Folder structure expected:
  products/
    PRODUCT-ID-001/
      front.jpg
      back.jpg
      left.jpg       (optional)
      right.jpg      (optional)
    PRODUCT-ID-002/
      ...

Workflow per product folder:
  1. Find images by filename (front/back/left/right)
  2. POST images → receive job_id
  3. Poll GET status until completed / failed
  4. POST product-variant with three_d_model_id → variant attached to product
"""

import os
import sys
import time
import json
import requests
from pathlib import Path

# ── Configuration ─────────────────────────────────────────────────────────────

API_KEY       = os.getenv("WIDGET_API_KEY", "YOUR_API_KEY")
BASE_URL      = "https://pierce-mto-poc.etals.se/api/v1/widget"
PRODUCTS_DIR  = "./products"      # root folder that contains one subfolder per product
POLL_INTERVAL = 30                # seconds between status-check requests
MAX_POLLS     = 40                # 40 × 30 s = 20 minutes max wait per job

# Map from lowercase filename stem → API field name
IMAGE_FIELD_MAP = {
    "front": "reference_image_front",
    "back":  "reference_image_back",
    "left":  "reference_image_left",
    "right": "reference_image_right",
}

# Supported image extensions
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

# ── Helpers ───────────────────────────────────────────────────────────────────

def auth_headers() -> dict:
    return {"Authorization": f"Bearer {API_KEY}"}


def find_images(folder: Path) -> dict[str, Path]:
    """Return {view: path} for images whose stem matches front/back/left/right."""
    found = {}
    for file in folder.iterdir():
        if not file.is_file():
            continue
        if file.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        stem = file.stem.lower()
        if stem in IMAGE_FIELD_MAP:
            found[stem] = file
    return found


# ── API calls ─────────────────────────────────────────────────────────────────

def submit_generation_job(product_id: str, images: dict[str, Path]) -> str:
    """Upload images and start a generation job. Returns job_id."""
    url = f"{BASE_URL}/three-d-model-generations"

    opened_files = []
    try:
        files = []
        for view, path in images.items():
            field = IMAGE_FIELD_MAP[view]
            f = open(path, "rb")
            opened_files.append(f)
            files.append((field, (path.name, f, "image/jpeg")))

        data = {"name": f"Model for {product_id}"}
        response = requests.post(url, headers=auth_headers(), files=files, data=data)
        response.raise_for_status()
        return response.json()["job_id"]

    finally:
        for f in opened_files:
            f.close()


def poll_until_done(job_id: str) -> dict:
    """Poll job status until completed or failed. Returns completed response dict."""
    url = f"{BASE_URL}/three-d-model-generations/{job_id}"

    for attempt in range(1, MAX_POLLS + 1):
        response = requests.get(url, headers=auth_headers())
        response.raise_for_status()
        result = response.json()
        status = result["status"]

        progress = f" ({result['progress']}%)" if "progress" in result else ""
        print(f"    [{attempt}/{MAX_POLLS}] status={status}{progress}")

        if status == "completed":
            return result

        if status == "failed":
            raise RuntimeError(f"Generation job failed: {result.get('error', 'unknown')}")

        time.sleep(POLL_INTERVAL)

    raise TimeoutError(
        f"Job {job_id} did not finish after {MAX_POLLS * POLL_INTERVAL // 60} minutes"
    )


def create_variant(product_id: str, three_d_model_id: int) -> dict:
    """Create a product variant linked to the generated 3D model."""
    url = f"{BASE_URL}/product-variants"
    payload = {
        "product_id":      product_id,
        "name":            "Auto-generated 3D variant",
        "sku":             f"{product_id}-3D",
        "three_d_model_id": three_d_model_id,
    }
    response = requests.post(url, headers=auth_headers(), json=payload)
    response.raise_for_status()
    return response.json()


# ── Per-product logic ─────────────────────────────────────────────────────────

def process_folder(folder: Path) -> None:
    product_id = folder.name
    print(f"\n{'─' * 55}")
    print(f"  Product: {product_id}")

    # 1. Locate images
    images = find_images(folder)
    if "front" not in images:
        print("  SKIP – no 'front' image found (required by API)")
        return
    print(f"  Images found: {', '.join(sorted(images))}")

    # 2. Submit generation job
    print("  Submitting generation job …")
    job_id = submit_generation_job(product_id, images)
    print(f"  Job ID: {job_id}")

    # 3. Wait for completion
    print("  Polling for completion …")
    result = poll_until_done(job_id)
    model_id  = result["three_d_model_id"]
    model_url = result.get("model_url", "n/a")
    print(f"  3D model ready! id={model_id}  url={model_url}")

    # 4. Attach model to product variant
    print("  Creating product variant …")
    variant = create_variant(product_id, model_id)
    print(f"  Variant created – id={variant['id']}  sku={variant['sku']}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    if API_KEY == "YOUR_API_KEY":
        print("ERROR: Set your API key via the WIDGET_API_KEY environment variable")
        print("  Windows:  set WIDGET_API_KEY=your_key_here")
        print("  Linux/Mac: export WIDGET_API_KEY=your_key_here")
        sys.exit(1)

    products_root = Path(PRODUCTS_DIR)
    if not products_root.exists():
        print(f"ERROR: products directory not found: {products_root.resolve()}")
        sys.exit(1)

    folders = sorted(f for f in products_root.iterdir() if f.is_dir())
    if not folders:
        print("No product folders found.")
        sys.exit(0)

    print(f"Found {len(folders)} product folder(s): {[f.name for f in folders]}")

    succeeded, failed = [], []

    for folder in folders:
        try:
            process_folder(folder)
            succeeded.append(folder.name)
        except requests.HTTPError as e:
            body = e.response.text if e.response else ""
            print(f"  HTTP ERROR {e.response.status_code if e.response else '?'}: {body[:200]}")
            failed.append((folder.name, str(e)))
        except Exception as e:
            print(f"  ERROR: {e}")
            failed.append((folder.name, str(e)))

    print(f"\n{'═' * 55}")
    print(f"Done.  Success: {len(succeeded)}   Failed: {len(failed)}")
    if failed:
        print("\nFailed products:")
        for name, err in failed:
            print(f"  ✗ {name}: {err}")
    if succeeded:
        print("\nSucceeded products:")
        for name in succeeded:
            print(f"  ✓ {name}")


if __name__ == "__main__":
    main()
