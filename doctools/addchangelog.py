#!/usr/bin/env python3

'''
Inserts the latest CHANGELOG comment of a pull request at the top of core-changes.txt

usage: addchangelog.py <comments file> <MM-DD-YYYY>

The comments file is the output of
  gh api --paginate --slurp repos/<owner>/<repo>/issues/<number>/comments

Exits with 2 if there is no CHANGELOG comment, and with 1 if it is invalid.
'''

import json
import os
import re
import sys
import textwrap

TAGS = ('Added', 'Changed', 'Fixed', 'Removed', 'Note', 'Improved')
INDENT = ' ' * 11
MAINTAINERS = ('OWNER', 'MEMBER', 'COLLABORATOR')
NO_COMMENT = 2


def find_comment(path):
    with open(path, encoding='utf-8') as f:
        pages = json.load(f)
    found = [c['body'] for page in pages for c in page
             if c['body'].startswith('CHANGELOG') and c['author_association'] in MAINTAINERS]
    return found[-1] if found else None


def indent_of(line):
    return len(line) - len(line.lstrip())


def parse(comment):
    ''' Returns the author and a list of [tag, first line, [(line, is fenced), ...]] '''
    lines = comment.strip().expandtabs(4).splitlines()
    m = re.match(r'^CHANGELOG\s+([^:]+?)\s*:?\s*$', lines[0])
    if not m:
        sys.exit('The first line must be: CHANGELOG <author>')
    author = m.group(1)

    entries = []
    fenced = False
    for line in map(str.rstrip, lines[1:]):
        if line.lstrip().startswith('```'):
            # a fence before the first entry wraps the whole comment
            fenced = not fenced and bool(entries)
            continue
        m = re.match(r'^\s*(\w+)\s*:\s+(.+)$', line)
        if m and m.group(1) in TAGS and indent_of(line) < len(INDENT) and not fenced:
            entries.append([m.group(1), m.group(2), []])
        elif entries:
            entries[-1][2].append((line, fenced))
        elif line:
            sys.exit('Expected one of {}: {}'.format(', '.join(TAGS), line.strip()))
    if not entries:
        sys.exit('The comment has no entries')
    return author, entries


def split_blocks(first, lines):
    ''' Splits an entry into [kind, lines] blocks of kind 'text', 'code' or 'blank' '''
    # code is fenced, or indented deeper than the text around it
    margin = min([len(INDENT)] + [indent_of(l) for l, fenced in lines if l and not fenced])
    blocks = [['text', [first]]]
    for line, fenced in lines:
        if not line:
            kind = 'blank'
        elif fenced or indent_of(line) > margin:
            kind = 'code'
        else:
            kind = 'text'
        if blocks[-1][0] != kind:
            blocks.append([kind, []])
        blocks[-1][1].append(line)
    if blocks[-1][0] == 'blank':
        blocks.pop()
    return blocks


def looks_like_tag(line):
    # buildcorechanges.py reads such a line as the start of a new entry
    return re.match(r'\s+[A-Za-z]+\s*:\s', line)


def wrap(text, first_indent):
    is_tag_line = first_indent != INDENT
    for width in range(100, 60, -1):
        lines = textwrap.wrap(text, width, initial_indent=first_indent,
                              subsequent_indent=INDENT, break_long_words=False,
                              break_on_hyphens=False)
        if not any(looks_like_tag(l + ' ') for l in lines[is_tag_line:]):
            return lines
    sys.exit('Cannot wrap without a line starting with "word:": ' + text)


def format_entry(tag, first, lines):
    out = []
    blocks = split_blocks(first, lines)
    code_indent = min([indent_of(l) for kind, ls in blocks if kind == 'code' for l in ls] or [0])
    for kind, block in blocks:
        if kind == 'blank':
            out.append('')
        elif kind == 'text':
            out += wrap(' '.join(map(str.strip, block)), INDENT if out else '{:>9}: '.format(tag))
        else:
            for line in block:
                line = INDENT + '  ' + line[code_indent:]
                if looks_like_tag(line):
                    sys.exit('A code line cannot start with "word: ": ' + line.strip())
                out.append(line)
    return out


def main():
    commentsfile, date = sys.argv[1:]
    comment = find_comment(commentsfile)
    if comment is None:
        print('No CHANGELOG comment from a maintainer', file=sys.stderr)
        sys.exit(NO_COMMENT)
    author, entries = parse(comment)

    block = ['{} {}:'.format(date, author)]
    for entry in entries:
        block += format_entry(*entry)

    path = os.path.join(os.path.dirname(os.path.realpath(__file__)),
                        '..', 'pol-core', 'doc', 'core-changes.txt')
    with open(path, encoding='utf-8') as f:
        version, rest = f.read().split('\n', 1)
    if not version.startswith('-- POL'):
        sys.exit('core-changes.txt does not start with a version line')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join([version] + block) + '\n' + rest)


if __name__ == '__main__':
    main()
