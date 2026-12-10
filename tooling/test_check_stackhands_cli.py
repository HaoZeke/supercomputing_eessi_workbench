#!/usr/bin/env python3
"""Unit tests for tooling/check_stackhands_cli.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_stackhands_cli as cli


class StackhandsCliCheckTests(unittest.TestCase):
    def test_valid_commands_pass(self):
        sample = """
```bash
eval "$(eessi-arch-guard --shell --strict)"
eessi-arch-guard --dry-run --json
eessi-arch-guard --check-submit --target x86_64/amd/zen4
eb-stack stack shard --build-list zen4.list --easyconfigs ec --shards 8 --inode-quota 500000 --out-dir shards
eb-stack stack admit --quota-json q.json --footprint 351000 --job 4411 --reservations res
eb-pipeline check --site site.toml
eb-pipeline run --site site.toml --list stack.yaml --target cpu --build-type production --result result.json
eb-pipeline verify --site site.toml --target cpu --build-type production --from result.json
eb-pipeline closure publish --site site.toml --out demo.tar.zst demo/1.0
eb-staged-rebuild run --software /sw --modules /mod -- GROMACS.eb --rebuild
eb-keep-logs failed 1 GROMACS /logs /tmp/eb
eb-keep-logs rotate /logs --compress-after 7 --delete-after 30
rfc9162-sidecar prove --dir /prov --path mod.lua
```
"""
        self.assertEqual(cli.check_markdown_text(sample, "valid.md"), [])

    def test_program_output_and_the_vm_helper_are_not_commands_to_reject(self):
        sample = (
            "```output\neb-local audit-isa: no instruction beyond x86_64/amd/zen2\n```\n"
            "```bash\neb-local __vm-run --mode kvm --cpu-target x86_64/amd/zen2 -- true\n```\n"
            "```bash\neb-stack ledger head --log ledger.jsonl\n```\n"
        )
        self.assertEqual(cli.check_markdown_text(sample, "output.md"), [])

    def test_ledger_commands_the_source_lacks_are_rejected(self):
        for sub in ("init", "list", "verify-proof"):
            with self.subTest(sub=sub):
                bad = f"```bash\neb-stack ledger {sub} --log ledger.jsonl\n```"
                self.assertTrue(cli.check_markdown_text(bad, "bad.md"))

    def test_fabricated_commands_are_rejected(self):
        bad_cases = [
            "```bash\neessi-arch-guard exec -- python3 app.py\n```",
            "```bash\neessi-arch-guard check\n```",
            "```bash\neb-stack plan --easystack stack.yaml --inode-budget 500000\n```",
            "```bash\neb-stack summary plan.json\n```",
            "```bash\neb-pipeline run --site site.toml --easystack stack.yaml\n```",
            "```bash\neb-staged-rebuild --live-root /sw --stage-root /st -- eb foo.eb\n```",
            "```bash\neb-keep-logs wrap --log-root /logs -- eb foo.eb\n```",
            "```bash\neb-keep-logs rotate --log-root /logs --keep-days 30 --max-bytes 2G\n```",
            "Use `eb-local --user foo.eb` to build.",
        ]
        for md in bad_cases:
            with self.subTest(md=md):
                errs = cli.check_markdown_text(md, "bad.md")
                self.assertTrue(errs, f"expected failure for {md!r}")


if __name__ == "__main__":
    unittest.main()
