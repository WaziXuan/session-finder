"""Cross-client handoff behavior, using isolated transcripts only."""
import json
from contextlib import closing

import tests.test_hermes as hm
from tests.sf_testkit import CL_PARENT, CX_CHILD, FinderCase, cl_session, cx_session

MAIN = hm.MAIN


class HandoffTest(FinderCase):
    def setUp(self):
        super().setUp()
        self.cl = cl_session(self.roots['cl'], CL_PARENT, first='ORIGINAL SCOPE')
        self.cx = cx_session(self.roots['cx'], CX_CHILD, first='ORIGINAL SCOPE')
        self.db = self.hermes_home / 'state.db'
        self.t = 1796300000.0
        with closing(self.connect()) as conn:
            conn.executescript(hm.SCHEMA)
        hm.HermesTest.session(self, MAIN)
        self.append('user', 'ORIGINAL SCOPE', ('hm',))
        for i in range(26):
            self.append('user', f'Round {i}: ' + 'context ' * 100)
            self.append('assistant', 'background ' * 500)
        self.append('user', 'CORRECTED SCOPE: read only.')
        self.append('assistant', 'VERIFIED: fixture is readable.')
        self.append('user', 'WAIT FOR APPROVAL before any deployment.')
        self.append('assistant', 'Progress:\n- DONE: fixture checked\n- PENDING: approval')
        self.tags = (f'cl|{CL_PARENT}', f'cx|{CX_CHILD}', f'hm|{MAIN}')

    connect = hm.HermesTest.connect
    run_sql = hm.HermesTest.run_sql

    def append(self, role, text, sources=('cl', 'cx', 'hm')):
        for key in sources:
            if key == 'hm':
                hm.HermesTest.msg(self, MAIN, role, text)
                continue
            record = {'timestamp': '2026-11-20T10:01:00Z'}
            if key == 'cl':
                record.update(type=role, message={'role': role, 'content': [{'type': 'text', 'text': text}]})
            else:
                record.update(type='response_item', payload={'type': 'message', 'role': role, 'content': [{'type': 'input_text' if role == 'user' else 'output_text', 'text': text}]})
            with getattr(self, key).open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(record) + '\n')

    def test_handoff_retains_original_corrections_verification_and_approval(self):
        for tag in self.tags:
            with self.subTest(tag=tag):
                rc, out = self.show(tag, handoff=True)
                self.assertEqual(rc, 0, out)
                for text in ('ORIGINAL SCOPE', 'CORRECTED SCOPE', 'VERIFIED:', 'WAIT FOR APPROVAL', '\n- PENDING: approval'):
                    self.assertIn(text, out)
                self.assertEqual(out.count('WAIT FOR APPROVAL'), 1)
                self.assertIn('omitted', out)
                self.assertLessEqual(len(out), 12_000)

    def test_unknown_id_does_not_report_success(self):
        rc, out = self.show('cl|deadbeef', handoff=True)
        self.assertNotEqual(rc, 0)
        self.assertIn('no session matched', out)
