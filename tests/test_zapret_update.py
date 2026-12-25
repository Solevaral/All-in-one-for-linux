from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess
import aio

class Update(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.binary = self.root / 'zapret-rust'
        self.binary.write_text('old')
        self.conf = self.root / 'conf.env'
        self.source = self.root / 'input ; $(false)'
        self.source.write_text('settings')
        self.log = self.root / 'calls'
        self.ctl = self.root / 'systemctl'

    def update(self, status=0, fail=0, cancel=False):
        self.ctl.write_text(f'''#!/bin/sh
echo "$1" >> "{self.log}"
case "$1" in
is-active) exit {status} ;;
try-restart) exit {fail} ;;
esac
''')
        self.ctl.chmod(0o755)
        def execute(args, check):
            if cancel:
                return subprocess.CompletedProcess(args,126)
            args[4] = args[4].replace('/opt/allinone/zapret',str(self.root)).replace('/usr/bin/systemctl',str(self.ctl))
            return subprocess.run(args,capture_output=True)
        with patch.object(aio,'ZAPRET_DIR',self.root), patch.object(aio,'download',lambda url,p,name:p.write_text('new')), patch.object(aio,'run_root',side_effect=execute) as run, patch.object(aio,'write_text'), patch.object(aio,'refresh_menu'), patch.object(aio,'zapret_ready',return_value=True):
            try:
                aio.zapret_install(dict(browser_download_url='',name='test'),self.source)
            finally:
                run.assert_called_once()

    def test_active(self):
        self.conf.write_text('keep')
        self.update()
        self.assertEqual(self.conf.read_text(),'keep')
        self.assertEqual(self.binary.read_text(),'new')
        self.assertEqual(self.binary.stat().st_mode & 0o777,0o755)
        self.assertEqual(self.log.read_text().splitlines(),['is-active','try-restart'])

    def test_inactive(self):
        self.update(3)
        self.assertEqual(self.log.read_text().splitlines(),['is-active'])
        self.assertEqual(self.conf.read_text(),'settings')

    def test_first_install(self):
        self.binary.unlink()
        self.update(4)
        self.assertEqual(self.binary.read_text(),'new')
        self.assertEqual(self.log.read_text().splitlines(),['is-active'])

    def test_rollback(self):
        with self.assertRaises(aio.AioError):
            self.update(fail=1)
        self.assertEqual(self.binary.read_text(),'old')
        self.assertEqual(self.log.read_text().splitlines(),['is-active','try-restart','restart'])

    def test_cancel(self):
        with self.assertRaises(aio.AioError):
            self.update(cancel=True)
        self.assertFalse(self.log.exists())
        self.assertEqual(self.binary.read_text(),'old')

    def test_status_error(self):
        with self.assertRaises(aio.AioError):
            self.update(1)
        self.assertEqual(self.binary.read_text(),'old')

    def test_pkexec(self):
        with patch.object(aio.os,'geteuid',return_value=1000), patch.object(aio.sys.stdin,'isatty',return_value=False), patch.object(aio.shutil,'which',return_value='/usr/bin/pkexec'):
            self.assertEqual(aio.root_cmd(['cmd']),['pkexec','cmd'])
