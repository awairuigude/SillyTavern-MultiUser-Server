#!/usr/bin/env python3
"""Opt in one Myriad Stars account to plot guidance. Linux, Python 3.10+."""
import argparse
import copy
import json
import os
from pathlib import Path

from repair_silver_moon import apply, digest, restore

NAME = '明月秋青Myriad Stars'
ID = '6bf4418a-f37c-5e1d-a177-d355df041598'
TITLE = '💬 剧情引导｜忠实扩写与直接对白'
CONTENT = '''<control>
剧情引导模式开启。把本轮 <interactive_input> 中的普通叙述、中英文括号和所选剧情选项当作待演出的场景大纲。除非明确要求暂停、讨论设定或场外答复（OOC），否则直接写剧情。区分前情、修正与本轮新事件，不重演已完成的前情，不把写作指令塞进正文。
按指定的顺序、人物、对象、动机与结果逐项展开，用具体动作、现场对白和反应写出过程。可以补充符合人设的细节和来回对话。明确指定的剧情事实要保留，普通尝试、愿望和未指定的反应按世界规则与角色自主权处理。
凡大纲指定某人开口、询问、解释、劝说或回复，先在相应场景写出此人说的具体台词，再写对方回应。即使没有引号、只给了话意或要求自行组织措辞，也算明确授权。指定原话逐字保留，只给话意时按人物口吻写成直接对白。逐个落实说话者，不得换人、跳过或以“他说了……”“解释了一番”等旁白概述代替。
每次发言单独成段，格式为【角色名】：“实际台词”，填入真实称呼和具体话语。动作、神态和心理另起段落。标明“心里”、星号内的心声和作者备注不能当众说出，其他角色不能据此回应。纯动作或指定沉默时不强加对白。
可以为{{user}}写出本轮已授权的台词和配套动作。不得擅自添加新立场、承诺、决定或改变剧情走向。完整展开后再短续，遇到指定停笔点或下一项需玩家决定的选择即停。
</control>'''
SWITCHES = {'68': False, '71': True, '73': False, '75': False}
LABELS = {'68': '禁止转述', '71': '大纲流-续写', '73': '防抢话',
          '75': '用户输出格式', '77': '对话结束'}
# Match only the two known world-book directives. Never publish the world book.
DIRECTIVES = {
    '2': ('098450edc5b302349074d7e1ee29d73e0431a6e18b9dc15951a37332e761d117',
          '仅当预设明确开启剧情引导模式，且本轮指定{{user}}开口或给出其发言意图时，按原意写出直接对白。其他情况不得替{{user}}补写未明确说出的台词。角色只能对{{user}}已说出口的内容和可观察行为作出回应'),
    '4': ('9dfccf56358c7b1015b598aa3d5c25da6a0494851ec058daea9ccf8e14100359',
          '复述既定开场发言，或预设明确开启剧情引导模式且本轮指定{{user}}发言时，必须使用【{{user}}】：“具体台词”。已授权的发言即使只给出话意也要写成直接对白。除此之外不得代写{{user}}发言，不得替{{user}}决定新行动。'),
}


def entry(rows, key):
    matches = [r for r in rows if r['identifier'] == key]
    if len(matches) != 1:
        raise ValueError(f'Missing or duplicate prompt {key}')
    return matches[0]


def update_prompts(preset):
    prompts = preset['prompts']
    orders = preset['prompt_order']
    if len(orders) != 1 or str(orders[0]['character_id']) != '100001':
        raise ValueError('Unsupported prompt order')
    order = orders[0]['order']
    for key, label in LABELS.items():
        if label not in entry(prompts, key)['name']:
            raise ValueError('Unsupported Myriad Stars version')
    if any(entry(order, k)['enabled'] for k in ('67', '69', '70', '72', '74', '76')):
        raise ValueError('Conflicting dialogue mode enabled. Review it first.')
    for rows in (prompts, order):
        for key, enabled in SWITCHES.items():
            entry(rows, key)['enabled'] = enabled
        stop = rows.index(entry(rows, '77'))
        if any(r['identifier'] == ID for r in rows):
            existing = entry(rows, ID)
            if rows.index(existing) != stop - 1 or (rows is prompts and
                    (existing.get('content') != CONTENT or existing.get('name') != TITLE
                     or existing.get('role') != 'system')):
                raise ValueError('Existing guidance was edited, merge manually')
            existing['enabled'] = True
            continue
        if not stop or rows[stop - 1]['identifier'] != '76':
            raise ValueError('Unexpected dialogue section')
        new = copy.deepcopy(entry(rows, '71'))
        new['identifier'] = ID
        if rows is prompts:
            if (new['role'] != 'system' or new['injection_position'] != 0
                    or new.get('marker') or new.get('system_prompt')):
                raise ValueError('Unsupported outline prompt')
            new.update(name=TITLE, content=CONTENT)
        rows.insert(stop, new)


def update_book(book):
    for uid, (expected, replacement) in DIRECTIVES.items():
        row = book['entries'][uid]
        if row.get('disable') or not row.get('constant'):
            raise ValueError('Unexpected world-book activation')
        lines = row['content'].splitlines(keepends=True)
        hits = 0
        for i, line in enumerate(lines):
            sentence = line.strip().removeprefix('- ')
            if sentence == replacement or digest(sentence.encode()) == expected:
                lines[i] = line.replace(sentence, replacement, 1)
                hits += 1
        if hits != 1:
            raise ValueError('Unsupported world-book version')
        row['content'] = ''.join(lines)


def plan(root, world=None):
    paths = [root / 'OpenAI Settings' / (NAME + '.json'), root / 'settings.json']
    if world:
        if Path(world).name != world or not world.endswith('.json'):
            raise ValueError('Pass the JSON file name only')
        paths.append(root / 'worlds' / world)
    pending = []
    for path in paths:
        if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError('Use regular unlinked files')
        old = path.read_bytes()
        data = json.loads(old)
        before = copy.deepcopy(data)
        if path == paths[0]:
            update_prompts(data)
        elif path == paths[1]:
            current = data.get('oai_settings', {})
            if current.get('preset_settings_openai') != NAME:
                continue
            update_prompts(current)
        else:
            update_book(data)
        if data != before:
            new = json.dumps(data, ensure_ascii=False, indent=4, allow_nan=False).encode()
            if json.loads(new) != data:
                raise ValueError('Serialization mismatch')
            pending.append((path, old, new))
    return pending


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('account', type=Path, help='One account directory under data/')
    cli.add_argument('--world', help='Optional file name under worlds/')
    action = cli.add_mutually_exclusive_group()
    action.add_argument('--apply', type=Path, metavar='NEW_PRIVATE_BACKUP_DIR')
    action.add_argument('--restore', type=Path, metavar='PRIVATE_BACKUP_DIR')
    args = cli.parse_args()
    root = args.account.resolve(strict=True)
    if args.account.is_symlink() or not root.is_dir():
        cli.error('Expected a single account directory')
    if args.restore:
        return restore(root, args.restore)
    pending = plan(root, args.world)
    print(f'files={len(pending)}')
    if args.apply:
        if args.apply.resolve().is_relative_to(root.parent):
            cli.error('Keep backups outside the data directory')
        os.umask(0o077)
        apply(root, pending, args.apply)
        print(f'updated={len(pending)}')


if __name__ == '__main__':
    main()
