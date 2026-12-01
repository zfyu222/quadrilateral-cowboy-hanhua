"""Visible strings verified in the official C++ source."""

REVISION = '67e5fdfdc185b647934dd37ef6346fcedf6af810'

FIELDS = (
    ('d3xp/Game_local.cpp', 'Event_hudMessage(', 'SAVING DISABLED IN THIS MAP.'),
    ('d3xp/Player.cpp', 'va(', '%d OF %d PHOTOS TAKEN'),
    ('d3xp/Player.cpp', 'deckList->Push( ', 'Bienjensu/086DX Rel. 7.139'),
    ('d3xp/Player.cpp', 'deckList->Push( ', 'Copyright (c) Bienjensu Research 1959-1981'),
    ('d3xp/Player.cpp', 'deckList->Push( ', 'All Rights Reserved.'),
    ('d3xp/Player.cpp', 'deckList->Push( ', "Type 'help' for command list."),
)


def native_fields():
    for index, (path, prefix, source) in enumerate(FIELDS):
        key = f'#str_{190000 + index}'
        yield path, prefix, source, key


def native_locator(path, key):
    return f'upstream/{path}#{key}'
