import os
import subprocess
import tempfile
import unittest
from pathlib import Path

INSTALLER = Path(__file__).resolve().parents[1] / 'install.ps1'


class WindowsInstallerSelection(unittest.TestCase):
    def select(self, clients=(), hermes=None, existing=()):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as tmp:
            root = Path(tmp)
            profile, local = root / 'profile', root / 'local'
            profile.mkdir()
            local.mkdir()
            for client in clients:
                (profile / client).mkdir()
            for client in existing:
                script = profile / client / 'skills' / 'session-finder' / 'scripts' / 'find_session.py'
                script.parent.mkdir(parents=True, exist_ok=True)
                script.touch()
            env = os.environ.copy()
            env.update(USERPROFILE=str(profile), LOCALAPPDATA=str(local), HERMES_HOME='')
            if hermes == 'default':
                (local / 'hermes').mkdir()
            elif hermes == 'custom':
                custom = root / 'custom-hermes'
                custom.mkdir()
                env['HERMES_HOME'] = str(custom)
            elif hermes == 'missing':
                env['HERMES_HOME'] = str(root / 'missing')
            prefix = '$ErrorActionPreference' + INSTALLER.read_text(encoding='utf-8').split('$ErrorActionPreference', 1)[1].split('Write-Host "[1/4]')[0]
            prefix = prefix.replace('$here = Split-Path -Parent $MyInvocation.MyCommand.Path', "$here = '" + str(INSTALLER.parent).replace("'", "''") + "'")
            setup = ''.join("$env:%s = '%s';" % (k, env[k].replace("'", "''")) for k in ('USERPROFILE', 'LOCALAPPDATA', 'HERMES_HOME'))
            code = setup + prefix + "\nWrite-Output ('SELECTED=' + $homeClient)\nWrite-Output ('SKILL=' + $skill)\n"
            result = subprocess.run(['pwsh', '-NoProfile', '-Command', code], capture_output=True, text=True, encoding='utf-8')
            return result

    def test_hermes_alone_default_or_custom(self):
        for home in ('default', 'custom'):
            with self.subTest(home=home):
                result = self.select(hermes=home)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('SELECTED=.hermes', result.stdout)
                self.assertIn('.hermes/skills/session-finder', result.stdout)
                self.assertNotIn('.workbuddy/skills/session-finder', result.stdout)

    def test_existing_hermes_stays_canonical_when_client_added(self):
        result = self.select(clients=['.codex'], hermes='default', existing=['.hermes'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('SELECTED=.hermes', result.stdout)

    def test_existing_traditional_host_takes_precedence(self):
        result = self.select(clients=['.claude', '.codex'], hermes='default', existing=['.codex'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('SELECTED=.codex', result.stdout)

    def test_traditional_preference_and_missing_hermes(self):
        result = self.select(clients=['.claude', '.codex'], hermes='default')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('SELECTED=.claude', result.stdout)
        self.assertNotEqual(self.select(hermes='missing').returncode, 0)
        self.assertNotEqual(self.select().returncode, 0)


if __name__ == '__main__':
    unittest.main()
