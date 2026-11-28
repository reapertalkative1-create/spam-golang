"""Run against the engine extracted by prepare.py using only synthetic diagnostics."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import engine
from diagnostics import SetupFailure
from go_runtime import OptionalTunnel
from windows_install import command


class WindowsSetupTests(unittest.TestCase):
    def test_child_failure_keeps_step_and_code_but_discards_credentials(self):
        progress = []
        args = [sys.executable, '-c', "print('password authentication failed for fake-private-value'); exit(17)"]
        with self.assertRaises(SetupFailure) as failed:
            command('tạo database', args, progress.append)
        self.assertIn('tạo database (mã 17)', str(failed.exception))
        self.assertIn('PostgreSQL từ chối', str(failed.exception))
        self.assertNotIn('fake-private-value', str(failed.exception) + str(progress))

    def test_tunnel_exit_is_retried_independently(self):
        base = engine.base
        with tempfile.TemporaryDirectory() as work:
            token = Path(work)/'token'
            binary = Path(work)/'connector'
            binary.touch()
            child = Mock()
            child.poll.return_value = 1
            with patch.object(base,'TUNNEL_TOKEN',token), patch.object(base,'CLOUDFLARED',binary), patch.object(base,'spawn',return_value=child) as spawn:
                tunnel = OptionalTunnel()
                tunnel.update(1)
                spawn.assert_not_called()
                token.write_text('fixture-never-send')
                tunnel.update(2)
                tunnel.update(3)
                self.assertEqual(spawn.call_count,1)
                tunnel.update(33)
                self.assertEqual(spawn.call_count,2)
                self.assertEqual(spawn.call_args.args[1][-2:],['--token-file',str(token)])
                tunnel.close()


if __name__ == '__main__':
    unittest.main()
