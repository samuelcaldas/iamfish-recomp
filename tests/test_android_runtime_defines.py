"""Unit tests for the preprocessor evaluator used by the Android runtime audit."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from android_runtime.defines import (  # noqa: E402
    ANDROID_DEFINES, LINUX_PLAYER_DEFINES, ConditionError, active_lines, evaluate_condition,
)


class ConditionTests(unittest.TestCase):
    def test_symbols_and_operators(self):
        self.assertTrue(evaluate_condition('UNITY_ANDROID', ANDROID_DEFINES))
        self.assertFalse(evaluate_condition('UNITY_STANDALONE_WIN', ANDROID_DEFINES))
        self.assertTrue(evaluate_condition('!UNITY_EDITOR', ANDROID_DEFINES))
        self.assertTrue(evaluate_condition('UNITY_STANDALONE_WIN || UNITY_ANDROID', ANDROID_DEFINES))
        self.assertFalse(evaluate_condition('UNITY_STANDALONE && UNITY_ANDROID', ANDROID_DEFINES))

    def test_parentheses_and_negated_group(self):
        expression = '!DISABLESTEAMWORKS && (UNITY_STANDALONE || STEAMWORKS_NET)'
        self.assertFalse(evaluate_condition(expression, ANDROID_DEFINES))
        self.assertTrue(evaluate_condition(expression, LINUX_PLAYER_DEFINES - {'DISABLESTEAMWORKS'}))

    def test_trailing_comment_and_unknown_symbols(self):
        self.assertFalse(evaluate_condition('UNITY_SWITCH // not a player here', ANDROID_DEFINES))

    def test_malformed_condition_raises(self):
        for bad in ('UNITY_ANDROID &&', '(UNITY_ANDROID', 'UNITY_ANDROID ==', ')'):
            with self.subTest(expression=bad), self.assertRaises(ConditionError):
                evaluate_condition(bad, ANDROID_DEFINES)


class RegionTests(unittest.TestCase):
    SOURCE = [
        'a',
        '#if UNITY_STANDALONE_WIN || UNITY_ANDROID',
        'b',
        '#elif UNITY_ANDROID && !UNITY_EDITOR',
        'c',
        '#else',
        'd',
        '#endif',
        '#if !DISABLESTEAMWORKS && (UNITY_STANDALONE || STEAMWORKS_NET)',
        'e',
        '#endif',
    ]

    def test_android_regions(self):
        flags = active_lines(self.SOURCE, ANDROID_DEFINES)
        self.assertEqual(flags[0], True)
        self.assertEqual(flags[2], True)
        self.assertEqual([flags[i] for i in (4, 6, 9)], [False, False, False])
        self.assertEqual(flags[1], False)  # directives are not code

    def test_linux_else_branch_is_taken(self):
        flags = active_lines(self.SOURCE, LINUX_PLAYER_DEFINES)
        self.assertEqual(flags[6], True)
        self.assertEqual(flags[9], False)

    def test_nested_regions_and_unbalanced_file(self):
        nested = ['#if UNITY_ANDROID', '#if UNITY_64', 'x', '#endif', 'y', '#endif']
        self.assertEqual(active_lines(nested, ANDROID_DEFINES), [False, False, True, False, True, False])
        with self.assertRaises(ConditionError):
            active_lines(['#if UNITY_ANDROID', 'x'], ANDROID_DEFINES)
        with self.assertRaises(ConditionError):
            active_lines(['#endif'], ANDROID_DEFINES)


if __name__ == '__main__':
    unittest.main()
