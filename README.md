# 3D Model Creation Automation

Automation script for generating 3D product models via the Widget API.
Scans local product folders, submits reference images, polls for completion and attaches the generated model to the correct product variant — all without manual steps.

---

## How it works

```
products/
  PRODUCT-ID-001/
    front.jpg
    back.jpg
    left.jpg        ← optional
    right.jpg       ← optional
  PRODUCT-ID-002/
    front.png
    back.png
```

Each subfolder name is treated as the **product ID**.
Images must contain `front` / `back` / `left` / `right` in their filename (case-insensitive).

### Workflow per product

```
1. Scan folder → find images
2. POST /three-d-model-generations  →  receive job_id
3. Poll GET  /three-d-model-generations/{job_id}  every 30 s
4. On "completed" → extract three_d_model_id
5. POST /product-variants  →  variant linked to product + 3D model
```

---

## Setup

**Requirements:** Python 3.10+

```bash
pip install -r requirements.txt
```

Set your API key as an environment variable:

```bash
# Windows
set WIDGET_API_KEY=your_api_key_here

# Linux / macOS
export WIDGET_API_KEY=your_api_key_here
```

---

## Usage

```bash
python generate_3d_models.py
```

Place your product folders inside the `products/` directory next to the script, then run it.
The script processes all folders sequentially and prints a summary at the end.

---

## Configuration

All settings are at the top of `generate_3d_models.py`:

| Variable | Default | Description |
|---|---|---|
| `PRODUCTS_DIR` | `./products` | Root folder containing product subfolders |
| `POLL_INTERVAL` | `30` | Seconds between status-check requests |
| `MAX_POLLS` | `40` | Maximum poll attempts (40 × 30 s = 20 min) |

---

## Output example

```
Found 2 product folder(s): ['SHIRT-001', 'JACKET-042']

───────────────────────────────────────────────────────
  Product: SHIRT-001
  Images found: back, front, left, right
  Submitting generation job …
  Job ID: abc123
  Polling for completion …
    [1/40] status=processing (12%)
    [2/40] status=processing (45%)
    [3/40] status=completed
  3D model ready! id=42  url=https://…/generated.glb
  Creating product variant …
  Variant created – id=5  sku=SHIRT-001-3D

═══════════════════════════════════════════════════════
Done.  Success: 2   Failed: 0
```

---

## API reference

Based on **Widget API Documentation v1.0**
Base URL: `https://pierce-mto-poc.etals.se/api/v1/widget`

Endpoints used:
- `POST /three-d-model-generations` — submit images, start generation job
- `GET  /three-d-model-generations/{jobId}` — poll job status
- `POST /product-variants` — attach generated model to product
