# Furniture catalog data and import

RoomStudio's catalog stores product metadata and provenance locally. It does not assume that an image or product URL proves the generated replacement matches an exact physical SKU.

## Start small

Begin with a small, manually curated catalog so category and preference tags are consistent. Use real supplier/product URLs and include attribution or applicable image-license notes when available. Do not invent price or dimensions. Leave unknown dimensions blank and set `dimensionsVerified=false`.

The importer accepts these CSV headers:

| Header | Required | Meaning |
|---|---|---|
| `id` | Yes | Stable unique product ID |
| `name` | Yes | Product name |
| `category` | Yes | Lowercase category such as `sofa`, `chair`, or `table` |
| `source` | Yes | Supplier, source site, or documented provenance |
| `productUrl` | No | HTTPS/HTTP source product page |
| `imageUrl` | No | HTTPS/HTTP product image URL |
| `attribution` | No | Attribution/license/usage note |
| `widthMm`, `heightMm`, `depthMm` | No | Dimensions in millimeters |
| `dimensionsVerified` | No | `true` only when all three dimensions are sourced and verified |
| `styleTags` | No | Semicolon-separated styles, e.g. `Scandinavian;Japandi` |
| `colorMaterial` | No | Semicolon-separated terms, e.g. `beige;linen;oak` |
| `price`, `currency` | No | Sourced price and currency code |
| `enabled` | No | Whether a product is available to the recommender, defaults to true |

CSV quoting rules still apply if a field contains a comma. Use semicolons inside the list-like tag fields.

## Safe import process

1. Copy a supplier-approved catalog export to a local file outside source-control if it contains licensed/private data.
2. Validate without writing:
   ```powershell
   .\.venv\Scripts\python.exe scripts\import_furniture_catalog.py D:\catalogs\roomstudio.csv
   ```
3. Review the JSON report. Correct invalid URLs, duplicate IDs, missing provenance, and unverified dimensions.
4. Import only after review:
   ```powershell
   .\.venv\Scripts\python.exe scripts\import_furniture_catalog.py D:\catalogs\roomstudio.csv --apply
   ```
5. Open the RoomStudio catalog panel and review product details before using one for replacement.

The script is dry-run by default and adds only new product IDs. It does not scrape suppliers or download/copy product images. It validates HTTP/HTTPS links, required source fields, numeric prices, dimension values and the rule that verified dimensions require width, height and depth. Existing IDs are skipped rather than overwritten.

## Recommendations and limits

The first recommender ranks catalog products using explicit selections and visible style/material/category tags. Hard filters for category, price, and supplied width/depth can filter candidates, but unknown dimensions are not treated as proof of fit. Catalog metadata is appended as textual guidance to SDXL inpainting; unless separately verified, the image is an illustrative design result rather than an exact product rendering.
