"""Tests for the household passcode."""

import os

import pytest

import audera.dal.settings as settings_dal
from audera.domains import household
from audera.models.settings import Settings


@pytest.fixture
def settings_file(audera_home):
    settings_dal.create(Settings(plexamp_host='localhost', snapserver_host='localhost'))


def test_no_passcode_accepts_any_digits(settings_file):
    assert not household.has_passcode()
    assert household.check_passcode('')
    assert household.check_passcode('1234')


def test_set_and_check(settings_file):
    household.set_passcode('2580')
    assert household.has_passcode()
    assert household.check_passcode('2580')
    assert not household.check_passcode('2581')


def test_the_hash_stays_in_settings_json(settings_file):
    """A restart reads `settings.json` again, so the hash is in the file and the digits are not."""
    household.set_passcode('12345678')
    text = open(os.path.join(settings_dal.PATH, settings_dal.FILE_NAME)).read()
    assert settings_dal.get().passcode_hash in text
    assert '12345678' not in text


def test_change_replaces_the_old_passcode(settings_file):
    old = household.set_passcode('1111')
    new = household.set_passcode('2222', '1111')
    assert old and not household.is_open_to(old)
    assert new and household.is_open_to(new)
    assert not household.check_passcode('1111')
    assert household.check_passcode('2222')


def test_a_wrong_passcode_changes_nothing(settings_file):
    household.set_passcode('1111')
    saved = settings_dal.get()
    assert household.set_passcode('2222') is None
    assert household.set_passcode('2222', '0000') is None
    assert not household.turn_off_passcode('0000')
    assert settings_dal.get() == saved
    assert household.turn_off_passcode('1111')
    assert not household.has_passcode()


@pytest.mark.parametrize('digits', ['123', '123456789', '12a4', '', '١٢٣٤', ' 1234'])
def test_set_rejects_anything_but_4_to_8_digits(settings_file, digits):
    assert not household.is_valid(digits)
    with pytest.raises(ValueError):
        household.set_passcode(digits)
    assert not household.has_passcode()


def test_reset(settings_file):
    household.set_passcode('2580')
    assert household.reset_passcode()
    assert not household.has_passcode()
    assert not household.reset_passcode()


def test_a_reset_during_a_check_raises_no_error(settings_file, monkeypatch):
    """The CLI resets the passcode from another process, so a reset can land right after Audera reads the file."""
    household.set_passcode('2580')
    get = settings_dal.get

    def _get() -> Settings:
        monkeypatch.setattr(settings_dal, 'get', get)
        settings = get()
        household.reset_passcode()
        return settings

    monkeypatch.setattr(settings_dal, 'get', _get)
    assert household.check_passcode('2580')
    assert not household.has_passcode()


def test_reset_without_a_settings_file(audera_home):
    assert not household.reset_passcode()
