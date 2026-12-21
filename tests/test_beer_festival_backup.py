import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "roles/beer_festival_backup/files/homelab-beer-festival-backup"


class Backup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        docker = self.root / "docker"
        docker.write_text("""#!/bin/bash
case "$*" in
  *pg_dump*) echo archive; test "$FAIL" != dump ;;
  *pg_restore*) grep -qx archive && test "$FAIL" != verify ;;
  *) exit 2 ;;
esac
""")
        docker.chmod(0o755)
        self.old = self.root / "postgres-20250101T000000Z.dump"
        self.old.touch()

    def backup(self, fail="", keep="1"):
        return subprocess.run(["bash", SCRIPT, keep], cwd=self.root, capture_output=True,
                              env={"PATH": f"{self.root}:/usr/bin:/bin", "FAIL": fail})

    def test_only_verified_archives_replace_old_backups(self):
        for fail in ("dump", "verify"):
            self.assertNotEqual(self.backup(fail).returncode, 0)
            self.assertEqual(list(self.root.glob("*.dump")), [self.old])
            self.assertFalse(list(self.root.glob(".pgdump.*")))
        self.assertNotEqual(self.backup(keep="0").returncode, 0)
        self.assertTrue(self.old.exists())

    def test_rotation_preserves_manual_backups(self):
        manual = self.root / "pre-import.dump"
        manual.touch()
        result = self.backup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.old.exists())
        self.assertTrue(manual.exists())
        archive, = self.root.glob("postgres-*.dump")
        self.assertEqual(archive.stat().st_mode & 0o777, 0o600)
