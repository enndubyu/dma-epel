#!/usr/bin/env python3
"""Update the current changelog author/EVR without changing release or history."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def git_config(directory, key):
    result = subprocess.run(['git', '-C', str(directory), 'config', '--get', key],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            universal_newlines=True)
    return result.stdout.strip() if result.returncode == 0 else ''


def identity(directory):
    explicit = os.environ.get('RPM_PACKAGER', '').strip()
    if explicit:
        match = re.fullmatch(r'(.+?)\s*<([^<>]+)>', explicit)
        if not match:
            raise ValueError('RPM_PACKAGER must be Name <email>')
        name, email = match.groups()
    elif os.environ.get('GIT_AUTHOR_NAME') or os.environ.get('GIT_AUTHOR_EMAIL'):
        name = os.environ.get('GIT_AUTHOR_NAME', '')
        email = os.environ.get('GIT_AUTHOR_EMAIL', '')
    else:
        name = git_config(directory, 'user.name')
        email = git_config(directory, 'user.email')
        if not name or not email:
            defaults = json.loads(Path(__file__).with_name('packager.json').read_text(encoding='utf-8'))
            name, email = defaults['name'], defaults['email']
    name, email = name.strip(), email.strip()
    if (not name or not email or any(char in name + email for char in '\r\n<>')
            or any(char.isspace() for char in email)):
        raise ValueError('A single-line Git name and email are required')
    return '%s <%s>' % (name, email)


def update(spec, directory):
    author = identity(directory)
    evr = subprocess.check_output(
        ['rpmspec', '--define', 'dist %{nil}', '-q', '--srpm', '--qf',
         '%{VERSION}-%{RELEASE}', str(spec)], universal_newlines=True).strip()
    lines = spec.read_text(encoding='utf-8').splitlines()
    in_changelog = False
    for index, line in enumerate(lines):
        if line.strip() == '%changelog':
            in_changelog = True
        elif in_changelog and line.startswith('* '):
            match = re.match(r'^(\* [A-Za-z]{3} [A-Za-z]{3} +\d{1,2} \d{4})\s+', line)
            if not match:
                raise ValueError('Cannot recognize the current changelog date')
            # Identity is literal text; avoid interpreting percent signs as RPM macros.
            lines[index] = '%s %s - %s' % (match.group(1), author.replace('%', '%%'), evr)
            break
    else:
        raise ValueError('The spec has no current changelog entry')
    with spec.open('w', encoding='utf-8', newline='\n') as stream:
        stream.write('\n'.join(lines) + '\n')
    print('Changelog author: %s; version-release: %s' % (author, evr))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: update-changelog.py SPEC PACKAGING_DIRECTORY')
    update(Path(sys.argv[1]), Path(sys.argv[2]))
