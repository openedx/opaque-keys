"""
Tests for the hash that OpaqueKey caches on each key instance.

Equal keys have to hash the same no matter how they were built, and a cached
hash must never leave the process that computed it, because ``str`` hashes are
randomized per process.
"""
import base64
import os
import pickle
import subprocess
import sys
import warnings
from unittest import TestCase

from hypothesis import HealthCheck, given, settings, strategies

from ccx_keys.locator import CCXLocator
from opaque_keys.edx.asides import AsideUsageKeyV2
from opaque_keys.edx.keys import (
    AssetKey,
    AsideUsageKey,
    BlockTypeKey,
    CourseKey,
    DefinitionKey,
    LearningContextKey,
    UsageKey,
)
from opaque_keys.edx.locations import Location, SlashSeparatedCourseKey
from opaque_keys.edx.locator import BlockUsageLocator, CourseLocator, LibraryLocatorV2, LibraryUsageLocatorV2
from opaque_keys.tests.strategies import keys_of_type

KEY_TYPES = (CourseKey, UsageKey, DefinitionKey, BlockTypeKey, AssetKey)

COURSE = 'course-v1:OpenedX+DemoX+Demo_Course'
USAGE = 'block-v1:OpenedX+DemoX+Demo_Course+type@problem+block@abc'


class EqualKeysHashTheSameTests(TestCase):
    """
    Keys that compare equal must have equal hashes, however they were built.
    """

    def assert_interchangeable(self, first, *others):
        """
        Assert that ``first`` and each of ``others`` are equal, hash the same,
        and find each other in dicts and sets.

        ``first`` has its hash cached before the comparisons. Each of the
        others computes its own.
        """
        hash(first)
        for other in others:
            with self.subTest(other=other):
                self.assertIsNot(other, first)
                self.assertEqual(other, first)
                self.assertEqual(first, other)
                self.assertEqual(hash(other), hash(first))
        lookup = {first: 'found'}
        for other in others:
            self.assertEqual(lookup[other], 'found')
        self.assertEqual(len({first, *others}), 1)

    def test_course_keys(self):
        self.assert_interchangeable(
            CourseKey.from_string(COURSE),
            CourseLocator('OpenedX', 'DemoX', 'Demo_Course'),
            UsageKey.from_string(USAGE).course_key,
            CourseLocator('OpenedX', 'DemoX', 'Other').replace(run='Demo_Course'),
            CourseLocator('OpenedX', 'DemoX', 'Demo_Course', branch='draft').for_branch(None),
            pickle.loads(pickle.dumps(CourseKey.from_string(COURSE))),
        )

    def test_usage_keys(self):
        course_key = CourseLocator('OpenedX', 'DemoX', 'Demo_Course')
        self.assert_interchangeable(
            UsageKey.from_string(USAGE),
            BlockUsageLocator(course_key, 'problem', 'abc'),
            CourseKey.from_string(COURSE).make_usage_key('problem', 'abc'),
            BlockUsageLocator(course_key, 'html', 'xyz').replace(block_type='problem', block_id='abc'),
            BlockUsageLocator(
                CourseLocator('Other', 'DemoX', 'Demo_Course'), 'problem', 'abc'
            ).replace(course_key=course_key),
            pickle.loads(pickle.dumps(UsageKey.from_string(USAGE))),
        )

    def test_equal_keys_of_different_classes(self):
        # These deprecated key classes compare equal to deprecated keys of
        # their parent classes, so their hashes have to match too.
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', DeprecationWarning)
            self.assert_interchangeable(
                SlashSeparatedCourseKey('org', 'course', 'run'),
                CourseKey.from_string('org/course/run'),
                CourseLocator('org', 'course', 'run', deprecated=True),
            )
            self.assert_interchangeable(
                Location('org', 'course', 'run', 'problem', 'abc'),
                CourseKey.from_string('org/course/run').make_usage_key('problem', 'abc'),
            )

    def test_library_v2_keys(self):
        self.assert_interchangeable(
            LearningContextKey.from_string('lib:OpenedX:mylib'),
            LibraryLocatorV2('OpenedX', 'mylib'),
            UsageKey.from_string('lb:OpenedX:mylib:problem:p1').lib_key,
        )
        self.assert_interchangeable(
            UsageKey.from_string('lb:OpenedX:mylib:problem:p1'),
            LibraryUsageLocatorV2(LibraryLocatorV2('OpenedX', 'mylib'), 'problem', 'p1'),
        )

    def test_aside_keys(self):
        self.assert_interchangeable(
            AsideUsageKey.from_string(
                'aside-usage-v2:block-v1$:OpenedX+DemoX+Demo_Course+type@problem+block@abc::tagging_aside'
            ),
            AsideUsageKeyV2(UsageKey.from_string(USAGE), 'tagging_aside'),
        )

    def test_ccx_keys(self):
        ccx_key = CCXLocator.from_course_locator(CourseLocator('OpenedX', 'DemoX', 'Demo_Course'), '7')
        self.assert_interchangeable(
            CourseKey.from_string('ccx-v1:OpenedX+DemoX+Demo_Course+ccx@7'),
            ccx_key,
        )
        self.assert_interchangeable(
            UsageKey.from_string('ccx-block-v1:OpenedX+DemoX+Demo_Course+ccx@7+type@problem+block@abc'),
            ccx_key.make_usage_key('problem', 'abc'),
        )


class CachedHashPickleTests(TestCase):
    """
    A cached hash must not survive pickling.
    """

    def test_cached_hash_not_reused_in_another_process(self):
        # Pickle a key in a process with a different string hash seed, after
        # caching its hash there. If the cached hash were pickled, the key
        # would carry the other process's hash and fail lookups here.
        seed = '2' if os.environ.get('PYTHONHASHSEED') == '1' else '1'
        script = '\n'.join([
            'import base64, pickle',
            'from opaque_keys.edx.keys import UsageKey',
            f'key = UsageKey.from_string({USAGE!r})',
            'print(hash(key))',
            'print(base64.b64encode(pickle.dumps(key, pickle.HIGHEST_PROTOCOL)).decode())',
        ])
        result = subprocess.run(
            [sys.executable, '-c', script],
            env={**os.environ, 'PYTHONHASHSEED': seed},
            capture_output=True,
            text=True,
            check=True,
        )
        other_process_hash, pickled = result.stdout.split()

        local_key = UsageKey.from_string(USAGE)
        # Make sure the two processes really do hash strings differently.
        self.assertNotEqual(int(other_process_hash), hash(local_key))

        unpickled = pickle.loads(base64.b64decode(pickled))
        self.assertEqual(unpickled, local_key)
        self.assertEqual(hash(unpickled), hash(local_key))
        self.assertEqual(hash(unpickled.course_key), hash(local_key.course_key))
        self.assertEqual({local_key: 'found'}[unpickled], 'found')


@given(key_type=strategies.sampled_from(KEY_TYPES), data=strategies.data())
@settings(suppress_health_check=[HealthCheck.too_slow])
def test_cached_hash_matches_rebuilt_keys(key_type, data):
    """
    For every installed key class, the cached hash matches the hash of the
    same key parsed again from its string or unpickled.
    """
    key = data.draw(keys_of_type(key_type))
    key_hash = hash(key)
    assert hash(key) == key_hash
    assert key_hash == hash(key._key)  # pylint: disable=protected-access

    # Some keys don't survive a string round trip (for example, a deprecated
    # CourseLocator drops its branch), so only compare hashes when they do.
    reparsed = key_type.from_string(str(key))
    if reparsed == key:
        assert hash(reparsed) == key_hash

    for protocol in (0, pickle.HIGHEST_PROTOCOL):
        unpickled = pickle.loads(pickle.dumps(key, protocol=protocol))
        assert unpickled == key
        assert hash(unpickled) == key_hash
