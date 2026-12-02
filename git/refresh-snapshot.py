#!/usr/bin/env python3
"""Refresh snapshot metadata, resetting Release for a different upstream commit."""
from pathlib import Path
import re
import sys


def refresh(text, commit, count, base):
    if not (re.fullmatch(r'[0-9a-f]{40}', commit)
            and re.fullmatch(r'[0-9]+', count)
            and re.fullmatch(r'[0-9]+(?:\.[0-9]+)*', base)):
        raise ValueError('Unsupported upstream version or Git metadata')
    original = re.findall(r'^%global commit ([0-9a-f]{40})\s*$', text, re.MULTILINE)
    releases = re.findall(r'^Release:[ \t]+([0-9]+)(%\{\?dist\})[ \t]*$', text, re.MULTILINE)
    if len(original) != 1 or len(releases) != 1:
        raise ValueError('Expected one commit macro and numeric Release with %{?dist}')
    release = releases[0][0] if original[0] == commit else '0'
    for key, value in [('commit', commit), ('git_count', count), ('base_version', base)]:
        text, changed = re.subn(r'^%global ' + key + r'[^\S\n]+[^\n]+$',
                                lambda match: '%global ' + key + ' ' + value,
                                text, flags=re.MULTILINE)
        if changed != 1:
            raise ValueError('Expected exactly one %global ' + key)
    text = re.sub(r'^Release:[^\n]+$',
                  lambda match: 'Release:        ' + release + '%{?dist}',
                  text, flags=re.MULTILINE)
    return text, release


if __name__ == '__main__':
    if len(sys.argv) != 6:
        raise SystemExit('Usage: refresh-snapshot.py INPUT_SPEC OUTPUT_SPEC COMMIT COUNT BASE_VERSION')
    source, destination, commit, count, base = sys.argv[1:]
    text, release = refresh(Path(source).read_text(encoding='utf-8'), commit, count, base)
    with Path(destination).open('w', encoding='utf-8', newline='\n') as stream:
        stream.write(text)
    print('Snapshot commit: %s; release: %s' % (commit, release))
