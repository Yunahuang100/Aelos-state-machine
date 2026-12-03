# -*- coding: utf-8 -*-
"""转移表的静态自检，作为 CI / 提 PR 前的门禁。

    python -m unittest tests.test_table_check -v
"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mission.state_defs import ALL_STATES, MASK, S0, S8, S9, TIMEOUT_S  # noqa: E402
from mission.fsm import TABLE  # noqa: E402
from tools.check_table import check  # noqa: E402


class TestTableIntegrity(unittest.TestCase):
    def test_no_problems(self):
        problems = check()
        self.assertEqual(problems, [], "转移表自检未通过：\n" + "\n".join(problems))

    def test_every_state_has_timeout_or_is_terminal(self):
        # S0 是充电待机，可以无限等；S8 是终态；其余状态都必须有超时值
        for s in ALL_STATES:
            if s in (S0, S8):
                continue
            self.assertIn(s, TIMEOUT_S, "S%d 没有登记超时值" % s)

    def test_terminal_states_only_reset(self):
        for s in (S8, S9):
            outs = [r for r in TABLE if r.state == s and r.next != s]
            self.assertEqual(len(outs), 1, "S%d 应只有一条出口（人工复位）" % s)
            self.assertEqual(outs[0].event, "RESET")

    def test_mask_states_are_valid(self):
        for s in MASK:
            self.assertIn(s, ALL_STATES)


if __name__ == "__main__":
    unittest.main(verbosity=2)
