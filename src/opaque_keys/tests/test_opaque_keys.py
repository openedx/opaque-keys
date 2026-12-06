"""
Tests of basic opaque key functionality, including from_string -> to_string
roundtripping.
"""
import copy
import json
import pickle
from unittest import TestCase, mock

from opaque_keys import OpaqueKey, InvalidKeyError


# The following key classes are all test keys, so don't worry that they don't
# provide implementations for: _from_string, _to_string, _from_deprecated_string,
# and/or _to_deprecated_string.
# pylint: disable=abstract-method
class DummyKey(OpaqueKey):
    """
    Key type for testing
    """
    KEY_TYPE = 'opaque_keys.testing'
    __slots__ = ()


class HexKey(DummyKey):
    """
    Key type for testing; _from_string takes hex values
    """
    KEY_FIELDS = ('value',)
    __slots__ = KEY_FIELDS
    CANONICAL_NAMESPACE = 'hex'

    def _to_string(self):
        return hex(self.value)

    @classmethod
    def _from_string(cls, serialized):
        if not serialized.startswith('0x'):
            raise InvalidKeyError(cls, serialized)
        try:
            return cls(int(serialized, 16))
        except (ValueError, TypeError) as error:
            raise InvalidKeyError(cls, serialized) from error


class HexKeyTwoFields(DummyKey):
    """
    Key type for testing; _from_string takes hex values
    """
    KEY_FIELDS = ('value', 'new_value')
    __slots__ = KEY_FIELDS

    def _to_string(self):
        # For some reason, pylint doesn't think this key has a `value` attribute
        return hex(self.value)  # pylint: disable=no-member

    @classmethod
    def _from_string(cls, serialized):
        raise InvalidKeyError(cls, serialized)


class Base10Key(DummyKey):
    """
    Key type for testing; _from_string takes base 10 values
    """
    KEY_FIELDS = ('value',)
    # Deliberately not using __slots__, to test both cases
    CANONICAL_NAMESPACE = 'base10'

    def _to_string(self):
        # For some reason, pylint doesn't think this key has a `value` attribute
        return str(self.value)  # pylint: disable=no-member

    @classmethod
    def _from_string(cls, serialized):
        try:
            return cls(int(serialized))
        except (ValueError, TypeError) as error:
            raise InvalidKeyError(cls, serialized) from error


class DictKey(DummyKey):
    """
    Key type for testing; _from_string takes dictionary values
    """
    KEY_FIELDS = ('value',)
    __slots__ = KEY_FIELDS
    CANONICAL_NAMESPACE = 'dict'

    def _to_string(self):
        # For some reason, pylint doesn't think this key has a `value` attribute
        return json.dumps(self.value)  # pylint: disable=no-member

    @classmethod
    def _from_string(cls, serialized):
        try:
            return cls(json.loads(serialized))
        except (ValueError, TypeError) as error:
            raise InvalidKeyError(cls, serialized) from error

    def __hash__(self):
        # pylint: disable-next=consider-using-generator, no-member
        return hash(type(self)) + sum([hash(elt) for elt in self.value.keys()])
# pylint: enable=abstract-method


class KeyTests(TestCase):
    """Basic namespace, from_string, and to_string tests."""
    def test_namespace_from_string(self):
        hex_key = DummyKey.from_string('hex:0x10')
        self.assertIsInstance(hex_key, HexKey)
        self.assertEqual(hex_key.value, 16)
        self.assertEqual(hex_key._to_string(), '0x10')  # pylint: disable=protected-access
        self.assertEqual(len(hex_key), len('hex:0x10'))

        base_key = DummyKey.from_string('base10:15')
        self.assertIsInstance(base_key, Base10Key)
        self.assertEqual(base_key.value, 15)
        self.assertEqual(base_key._to_string(), '15')  # pylint: disable=protected-access
        self.assertEqual(len(base_key), len('base10:15'))

        dict_key = DummyKey.from_string('dict:{"foo": "bar"}')
        self.assertIsInstance(dict_key, DictKey)
        self.assertEqual(dict_key.value, {"foo": "bar"})
        self.assertEqual(dict_key._to_string(), '{"foo": "bar"}')  # pylint: disable=protected-access
        self.assertEqual(len(dict_key), len('dict:{"foo": "bar"}'))

    def test_bad_keys(self):
        with self.assertRaises(InvalidKeyError):
            DummyKey.from_string('hex:10')

        with self.assertRaises(InvalidKeyError):
            DummyKey.from_string('hex:0xZZ')

        with self.assertRaises(InvalidKeyError):
            DummyKey.from_string('base10:0x10')

        with self.assertRaises(InvalidKeyError):
            DummyKey.from_string('dict:abcd')

        with self.assertRaises(InvalidKeyError):
            DummyKey.from_string('\xfb:abcd')

    def test_unknown_namespace(self):
        with self.assertRaises(InvalidKeyError):
            DummyKey.from_string('no_namespace:0x10')

    def test_no_namespace_from_string(self):
        with self.assertRaises(InvalidKeyError):
            DummyKey.from_string('0x10')

        with self.assertRaises(InvalidKeyError):
            DummyKey.from_string('15')

        with self.assertRaises(InvalidKeyError):
            DummyKey.from_string(None)

    def test_immutability(self):
        key = HexKey(10)

        with self.assertRaises(AttributeError):
            key.value = 11  # pylint: disable=attribute-defined-outside-init

        with self.assertRaises(AttributeError):
            del key.value

    def test_equality(self):
        self.assertEqual(DummyKey.from_string('hex:0x10'), DummyKey.from_string('hex:0x10'))
        self.assertNotEqual(DummyKey.from_string('hex:0x10'), DummyKey.from_string('base10:16'))

    def test_hash_equality(self):
        self.assertEqual(hash(DummyKey.from_string('hex:0x10')), hash(DummyKey.from_string('hex:0x10')))
        self.assertNotEqual(hash(DummyKey.from_string('hex:0x10')), hash(DummyKey.from_string('base10:16')))

    def test_constructor(self):
        with self.assertRaises(TypeError):
            HexKey()

        with self.assertRaises(TypeError):
            HexKey(foo='bar')

        with self.assertRaises(TypeError):
            HexKey(10, 20)

        with self.assertRaises(TypeError):
            HexKey(value=10, bar=20)

        with self.assertRaises(TypeError):
            HexKeyTwoFields(10, value=10)

        self.assertEqual(HexKey(10).value, 10)
        self.assertEqual(HexKey(value=10).value, 10)

    def test_replace(self):
        hex10 = HexKey(10)
        hex11 = hex10.replace(value=11)
        hex_copy = hex10.replace()

        self.assertNotEqual(id(hex10), id(hex11))
        self.assertEqual(id(hex10), id(hex_copy))
        self.assertNotEqual(hex10, hex11)
        self.assertEqual(hex10, hex_copy)
        self.assertEqual(HexKey(10), hex10)
        self.assertEqual(HexKey(11), hex11)

    def test_replace_deprecated_property(self):
        deprecated_hex10 = HexKey(10, deprecated=True)
        deprecated_hex11 = deprecated_hex10.replace(value=11)
        not_deprecated_hex10 = deprecated_hex10.replace(deprecated=False)
        deprecated_hex10_copy = deprecated_hex10.replace()

        self.assertNotEqual(deprecated_hex10, deprecated_hex11)
        self.assertEqual(deprecated_hex10, deprecated_hex10_copy)
        self.assertNotEqual(HexKey(10), deprecated_hex10)
        self.assertNotEqual(HexKey(11), deprecated_hex11)
        self.assertEqual(HexKey(10, deprecated=False), not_deprecated_hex10)

        self.assertTrue(deprecated_hex11.deprecated)
        self.assertTrue(deprecated_hex10_copy.deprecated)
        self.assertFalse(not_deprecated_hex10.deprecated)

    def test_copy(self):
        original = DictKey({'foo': 'bar'})
        copied = copy.copy(original)
        deep = copy.deepcopy(original)

        self.assertEqual(original, copied)
        self.assertEqual(id(original), id(copied))
        # For some reason, pylint doesn't think DictKey has a `value` attribute
        self.assertEqual(id(original.value), id(copied.value))  # pylint: disable=no-member

        self.assertEqual(original, deep)
        self.assertEqual(id(original), id(deep))
        self.assertEqual(id(original.value), id(deep.value))  # pylint: disable=no-member

        self.assertEqual(copy.deepcopy([original]), [original])

    def test_subclass(self):
        with self.assertRaises(InvalidKeyError):
            HexKey.from_string('base10:15')

        with self.assertRaises(InvalidKeyError):
            Base10Key.from_string('hex:0x10')

    def test_ordering(self):
        ten = HexKey(value=10)
        eleven = HexKey(value=11)

        self.assertLess(ten, eleven)
        self.assertLessEqual(ten, ten)
        self.assertLessEqual(ten, eleven)
        self.assertGreater(eleven, ten)
        self.assertGreaterEqual(eleven, eleven)
        self.assertGreaterEqual(eleven, ten)

    def test_non_ordering(self):
        # Verify that different key types aren't comparable
        ten = HexKey(value=10)
        twelve = Base10Key(value=12)

        # pylint: disable=pointless-statement
        with self.assertRaises(TypeError):
            ten < twelve

        with self.assertRaises(TypeError):
            ten > twelve

        with self.assertRaises(TypeError):
            ten <= twelve

        with self.assertRaises(TypeError):
            ten >= twelve

    def test_fallback(self):
        # Verify we cannot set more than one deprecated fallback option
        DictKey.set_deprecated_fallback(Base10Key)

        with self.assertRaises(AttributeError):
            DictKey.set_deprecated_fallback(HexKey)

    def test_pickle(self):
        ten = HexKey(value=10)
        deprecated_hex10 = ten.replace(deprecated=True)
        dec_ten = Base10Key(value=10)

        self.assertEqual(ten, pickle.loads(pickle.dumps(ten)))
        self.assertEqual(deprecated_hex10, pickle.loads(pickle.dumps(deprecated_hex10)))
        self.assertEqual(dec_ten, pickle.loads(pickle.dumps(dec_ten)))


class KeyHashCacheTests(TestCase):
    """
    Tests for the hash that OpaqueKey caches on each instance.

    HexKey uses ``__slots__`` and Base10Key uses an instance ``__dict__``, so
    every test covers both layouts.
    """
    # pylint: disable=protected-access

    KEYS = (HexKey(10), HexKey(10, deprecated=True), Base10Key(10))

    def test_hash_is_cached(self):
        for key in (HexKey(10), HexKey(10, deprecated=True), Base10Key(10)):
            with self.subTest(key=key):
                self.assertFalse(hasattr(key, '_hash'))
                key_hash = hash(key)
                self.assertEqual(key_hash, hash(key._key))
                self.assertEqual(key._hash, key_hash)

                # Later calls use the cached value instead of rebuilding _key.
                with mock.patch.object(type(key), '_key', new_callable=mock.PropertyMock) as key_prop:
                    self.assertEqual(hash(key), key_hash)
                    key_prop.assert_not_called()

    def test_cached_hash_is_immutable(self):
        key = HexKey(10)
        hash(key)
        with self.assertRaises(AttributeError):
            key._hash = 0
        with self.assertRaises(AttributeError):
            del key._hash

    def test_hash_not_cached_before_init_finishes(self):
        # Hashing a half-built key must not cache a hash of the missing fields.
        key = Base10Key.__new__(Base10Key)
        object.__setattr__(key, 'deprecated', False)
        hash(key)  # 'value' is still the class default, None
        self.assertFalse(hasattr(key, '_hash'))

        key.__setstate__({'value': 10, 'deprecated': False})
        self.assertEqual(hash(key), hash(Base10Key(10)))
        self.assertEqual(key, Base10Key(10))

    def test_eq_identity_fast_path(self):
        key = HexKey(10)
        with mock.patch.object(HexKey, '_key', new_callable=mock.PropertyMock) as key_prop:
            # assertEqual uses ==, with no identity shortcut of its own.
            self.assertEqual(key, key)
            key_prop.assert_not_called()

    def test_pickle_leaves_out_cached_hash(self):
        for key in self.KEYS:
            hash(key)
            state = key.__getstate__()
            self.assertEqual(set(state), set(key.KEY_FIELDS) | {'deprecated'})
            for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
                with self.subTest(key=key, protocol=protocol):
                    unpickled = pickle.loads(pickle.dumps(key, protocol=protocol))
                    self.assertIsNot(unpickled, key)
                    # The unpickled key computes its own hash on first use.
                    self.assertFalse(hasattr(unpickled, '_hash'))
                    self.assertEqual(unpickled, key)
                    self.assertEqual(hash(unpickled), hash(key))
                    self.assertEqual({key: 'found'}[unpickled], 'found')

    def test_copies_hash_the_same(self):
        for key in self.KEYS:
            with self.subTest(key=key):
                key_hash = hash(key)
                self.assertEqual(hash(copy.copy(key)), key_hash)
                self.assertEqual(hash(copy.deepcopy(key)), key_hash)
                copied_dict = copy.deepcopy({key: 'found'})
                self.assertEqual(copied_dict[type(key)(10, deprecated=key.deprecated)], 'found')

    def test_replace_gets_its_own_hash(self):
        hex10 = HexKey(10)
        hash(hex10)  # fill the cache before replacing

        hex11 = hex10.replace(value=11)
        self.assertNotEqual(hex11, hex10)
        self.assertEqual(hash(hex11), hash(HexKey(11)))

        deprecated = hex10.replace(deprecated=True)
        self.assertNotEqual(deprecated, hex10)
        self.assertEqual(hash(deprecated), hash(HexKey(10, deprecated=True)))

        back = hex11.replace(value=10)
        self.assertIsNot(back, hex10)
        self.assertEqual(back, hex10)
        self.assertEqual(hash(back), hash(hex10))

        lookup = {hex10: 'hex10', hex11: 'hex11', deprecated: 'deprecated'}
        self.assertEqual(lookup[HexKey(10)], 'hex10')
        self.assertEqual(lookup[HexKey(11)], 'hex11')
        self.assertEqual(lookup[HexKey(10, deprecated=True)], 'deprecated')

    def test_equal_keys_built_differently_hash_the_same(self):
        hashed_first = HexKey(16)
        hash(hashed_first)  # one side has a cached hash, the others don't
        for other in (
            DummyKey.from_string('hex:0x10'),
            HexKey(value=16),
            HexKey(11).replace(value=16),
            pickle.loads(pickle.dumps(HexKey(16))),
        ):
            with self.subTest(other=other):
                self.assertEqual(other, hashed_first)
                self.assertEqual(hash(other), hash(hashed_first))
                self.assertEqual(len({hashed_first, other}), 1)
