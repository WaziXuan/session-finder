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


class WindowsInstallerSync(unittest.TestCase):
    def run_sync(self, saved=None, env_root='', sync=False):
        with tempfile.TemporaryDirectory(dir=INSTALLER.parent) as tmp:
            local = Path(tmp)
            if saved is not None:
                state = local / 'session-finder'
                state.mkdir()
                (state / 'sync_root').write_text(saved, encoding='utf-8')
            script = INSTALLER.read_text(encoding='utf-8')
            fragment = script.split('Write-Host "[3/4] Self-test"', 1)[1].split('if (-not $root)', 1)[0]
            setup = """
$ErrorActionPreference = 'Stop'
$env:LOCALAPPDATA = '%s'
$env:SESSION_SYNC_ROOT = '%s'
$Sync = $%s
$SyncRoot = 'explicit-root'
$fs = 'finder.py'
$vpy = 'fake-python'
$global:calls = @()
function fake-python {
    $global:calls += ($args -join ' ')
    if ($args.Count -eq 2 -and $args[1] -eq 'sync-root') { return 'auto-discovered-root' }
}
""" % (str(local).replace("'", "''"), env_root.replace("'", "''"), str(sync).lower())
            code = setup + fragment + "\nWrite-Output ('CALLS=' + ($global:calls -join '|')); Write-Output ('ROOT=' + $root)"
            return subprocess.run(['pwsh', '-NoProfile', '-Command', code], capture_output=True, text=True, encoding='utf-8')

    def test_fresh_install_does_not_discover_sync(self):
        for saved in (None, '', '   \n'):
            with self.subTest(saved=saved):
                result = self.run_sync(saved=saved)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('finder.py list --limit 3 --host local', result.stdout)
                self.assertNotIn('finder.py sync-root', result.stdout)
                self.assertIn('ROOT=\n', result.stdout)

    def test_explicit_or_saved_sync_continues(self):
        for params in ({'saved': 'C:/sync'}, {'env_root': 'C:/sync'}, {'sync': True}):
            with self.subTest(params=params):
                result = self.run_sync(**params)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('finder.py sync-root', result.stdout)
                self.assertIn('ROOT=auto-discovered-root', result.stdout)


if __name__ == '__main__':
    unittest.main()
