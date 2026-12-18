# Food data

`foods_seed.csv` is the app's food table: 202 Pakistani foods with nutrition per 100 g as eaten, names in English, Roman Urdu and Urdu, search aliases, and portions in local units. A dietitian can edit it in Excel or Google Sheets and re-import it.

**Every value is a draft estimate and is marked `verified = no`.** The values come from typical home recipes and general figures in published food composition tables. They have not been measured or checked. The app shows an "estimated" tag on unverified foods. A dietitian should review each row before the pilot.

## How to review and re-import

1. Open `foods_seed.csv` in a spreadsheet. Save it as **CSV UTF-8** so the Urdu text survives.
2. Correct the values. Set `verified` to `yes` only on rows you have checked.
3. Check the file: `make seed-check`. It lists every problem with its row number and imports nothing.
4. Import it: `make seed` locally, or `docker compose exec api python -m app.foods.seed` with Docker.

Re-importing updates foods by `code`. A food deleted from the CSV is marked inactive in the database, not deleted, so old meal logs still work.

## Columns of `foods_seed.csv`

| Column | Meaning |
| --- | --- |
| `code` | Permanent id, lower case with `_` (for example `roti_wheat`). Do not change it after launch |
| `name_en`, `name_roman`, `name_ur` | Display names in English, Roman Urdu and Urdu |
| `category` | One of `breads`, `rice_dishes`, `daal_legumes`, `meat_curries`, `vegetables`, `snacks`, `sweets`, `drinks`, `breakfast`, `fruit`, `extras` |
| `kcal_100g` | Energy per 100 g. Must be within 15% (or 25 kcal) of 4 × carbs + 4 × protein + 9 × fat + 2 × fibre |
| `carbs_100g` | **Available** carbohydrate in grams, excluding fibre |
| `sugar_100g` | Sugars in grams, natural and added. Cannot be more than carbs |
| `fiber_100g`, `protein_100g`, `fat_100g` | Grams per 100 g |
| `sodium_mg_100g` | Sodium in milligrams per 100 g |
| `gi` | Glycaemic index (1 to 110), or empty when unknown or not useful |
| `fat_adjustable` | `yes` when the user can set the oil level (low, medium, high). Values are for medium oil |
| `is_fallback` | `yes` on the one generic row per category, used when the app cannot recognise a food |
| `verified` | `yes` only after a dietitian has checked the row |
| `portions` | Units and grams, separated by `\|`. The default has `*`. Example: `plate_small:150\|plate_medium:250*` |
| `aliases_en`, `aliases_roman`, `aliases_ur` | Other names people search for, separated by `\|`. Each name can belong to one food only |
| `data_source` | Where the values came from |
| `notes` | Anything else (for example "values for medium oil") |

## `portion_units.csv`

The label of each portion unit in English, Urdu and Roman Urdu (`katori`, `plate_medium`, `glass`). Add a row here before using a new unit in `foods_seed.csv`. The vision model uses the same unit codes (spec section 6).

## Choices worth checking

- Ambiguous words point to the stricter food: "chai" means chai with sugar, "lassi" means sweet lassi.
- Zarda and sweet biscuits are in `sweets`, so the sugar rule checks them.
- Biryani, karahi and nihari have separate home and restaurant rows, because restaurant versions carry much more oil.
- Halwa puri is one combined plate row (2 puri, halwa and chana).
