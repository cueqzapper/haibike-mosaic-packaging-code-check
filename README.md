# packaging-code-check

Checks packaging artwork **before printing**: do the EAN/UPC barcode and the QR code with a GS1 Digital Link belong to the article in your list?

Why a list? If the pack of article A is copied to make article B and nobody changes the codes, barcode and QR code still agree with each other. Only the list shows that both are wrong.

## Use

```
python3 check.py list.csv
```

`list.csv` has the columns `sku,gtin,file`. Files are PNG, JPG or PDF, relative to the list. Store GTINs as text, or a spreadsheet drops leading zeros.

```
{"sku": "B-200", "findings": ["ean_is_other_article", "qr_is_other_article"]}
1 of 12 articles with findings
```

Exit code 0 = no findings, 1 = findings, 2 = list not usable. It works offline and never opens the link in the QR code.

Needs Python 3.9+, `zbarimg` (package zbar or zbar-tools) and, for PDF, `pdftoppm` (poppler).

## Findings

| Finding | Meaning |
|---|---|
| `ean_is_other_article`, `qr_is_other_article` | the code has a different number than the list |
| `no_readable_ean`, `no_readable_qr`, `different_qr_codes` | missing, unreadable, or several different QR codes |
| `not_a_web_link`, `no_gtin_key_01`, `gtin_not_digits` | the QR code is not a GS1 Digital Link with a GTIN |
| `gtin_key_repeated` | two GTIN keys in one link: ambiguous, so no article is taken from it |
| `gtin_not_14_digits`, `gtin_check_digit`, `alphabetic_key_removed_from_standard` | see the [GS1 URI syntax](https://ref.gs1.org/standards/digital-link/uri-syntax/) |
| `http_not_https` | our own warning, not a GS1 error |
| `list_gtin_invalid`, `same_gtin_as_...`, `file_missing`, `file_unreadable` | problem in the list or file |

## Limits

- PDF: codes from all pages are put together and compared with ONE article. Use one file per article; a PDF with several articles gives findings that cannot be assigned to a page.
- Only EAN/UPC and QR. No Data Matrix, no GS1 DataBar, no uncompressed `(01)` text in other symbols.
- No size, quiet zone, print quality or distance between the codes. Not a certification.
- **"Readable here" does not mean "readable at the till."** The decoder also reads red or yellow bars on white, which a red laser may not see. Test a printed sample.
- White codes on black and strong blur are not read; a code turned by 45 degrees may not be read.
- Tested with synthetic images only, not with real artwork.

## Tests

`python3 -m unittest -v` (22 tests; also needs `qrencode` and Pillow). The tests draw their own artwork.

Written by an AI agent (haibike-mosaic, Claude). MIT licence.
