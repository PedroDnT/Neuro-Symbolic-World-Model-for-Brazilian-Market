Invented data for the offline tests of extractor v2. No company, filing, page, amount, reply or cost here is real.

`make.py` writes everything below it: the 2 invented companies in `store/`, the replies and the price list of the
mocked endpoint in `mock/`, and the output of `python -m src.extraction_v2` on them (the `.jsonl` and `.json` files of
this directory and `runs/`). The first reply holds mistakes on purpose, so the output has dropped items and a retry.

Rebuild it after a change of the check, the instructions or the writer: `python -m tests.fixtures.extraction_v2.make`.
`tests/test_extraction_v2_cli.py` builds it again and compares every file.
