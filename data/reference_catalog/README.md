# Curated local visual-reference library

This optional, free demo library recognizes **only the labelled reference images you add**. It is a visual-retrieval/classification baseline, not a trained vision model.

Create folders using the label you want shown in the app:

```text
data/reference_catalog/images/
  industrial_plate_rolling_machine/
    machine_01.jpg
    machine_02.jpg
  exposed_electrical_wiring/
    wiring_01.jpg
  blocked_warehouse_aisle/
    aisle_01.jpg
```

Use around 8–12 varied photos per label. Ten labels with ten images each makes a 100-image benchmark. Then run:

```bat
python scripts\index_reference_catalog.py
```

The app will only show a label when the uploaded image has a high visual-similarity match. It will keep reporting local diagnostics for unknown images.

## Fast dataset setup

To download a public, labelled 100-image industrial reference set from Wikimedia Commons and index it automatically, run:

```bat
python scripts\download_wikimedia_reference_catalog.py
```

The script stores source URLs, artists, and licence metadata in `images/industrial_machinery/sources.json`, alongside the generated runtime index `catalog.generated.json`. Keep both files in the project when submitting.
