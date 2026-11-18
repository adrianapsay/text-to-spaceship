# Slice run folders (made before the certify gate was hardened)

These three run folders come from the 3b vertical slice, before the harden branch made `certificate.json` and
`proof.md` exist only for a variant the one gate certified. Back then V4 copied V3's certificate and proof into every
variant that had a layout, certified or not.

Review 2 (fix 1) removed the `certificate.json` and `proof.md` of every variant here whose `variant.json` says
`"certified": false`: v1-s1 to v1-s3 and v4-s1 to v4-s3 of `run-20261115-044356-d2ac`, and v1-s1 to v1-s3 of
`run-20261115-044406-6671`. Their `geometry.json` still says `"certificate": "certificate.json"`, because it was
written before the gate existed; that file is gone on purpose. The certified variants (v4-s1 to v4-s3 of
`run-20261115-044406-6671`) keep both files.

A run made with today's code writes `failure_report.md` instead for a variant that is not certified.
