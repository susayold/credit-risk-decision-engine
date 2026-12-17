# Portable ZIP preflight

Put only already-approved public files into a separate, stable staging
directory. This helper is not a data-classification tool. Do not use a
development workspace, raw-data directory or live synchronized folder as
its source. This step does not rebuild the scorecard or deploy the site.

From the project root, use independent staging and output paths:

    python scripts/07_package_portable_zip.py reviewed-stage deliveries/Project3-review.zip

The output must be outside staging. Symbolic links, junctions/reparse points,
and non-regular staged files are refused; Git and Python caches are omitted.
Choose physical paths rather than alias paths. The package is built beside
the destination and its inventory and CRCs are checked before replacing any
previous ZIP. A failed preflight or integrity check leaves the prior ZIP
untouched. Review the actual file set separately before sharing it.
