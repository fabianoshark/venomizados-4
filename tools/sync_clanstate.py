#!/usr/bin/env python3
"""Atualiza o index.html do ranking Venomizados #4 a partir do ClanState.json do Marvel Snap.

Uso:
    python3 -I tools/sync_clanstate.py CAMINHO/ClanState.json index.html [--dry-run]

Regras:
- Lê só a aliança "Venomizados #4".
- Semana = Key de TimePeriodState.TimePeriodList (terça de encerramento).
  Cube = CubePoints, Bounty = BountyPoints, Total = Cube + Bounty.
- Grava só semanas encerradas (Key <= LastCycleKey); a semana em andamento fica de fora.
- Uma semana do arquivo substitui a mesma semana no HTML pela tabela completa (full = true),
  mantendo o mês de referência e a nota que já existiam.
- Semanas que estão no HTML e não estão mais no arquivo são mantidas.
"""
import json
import re
import sys
from datetime import date

CLAN_NAME = 'Venomizados #4'

# Nome no jogo -> nome usado no ranking (para somar com as semanas antigas dos banners)
ALIASES = {
    'тнuяяzу Ϟ': 'THURRZY',
    '么ᶜᵉᶦᶠᵉᶦʳᵒ╰‿╯': '么ceifeiro',
}

DATA_RE = re.compile(r'(<script type="application/json" id="dados">\n)(.*?)(\n</script>)', re.S)


def display_name(raw):
    name = ' '.join(str(raw).split())
    return ALIASES.get(name, name)


def load_clan(path):
    with open(path, 'rb') as f:
        data = json.loads(f.read().decode('utf-8-sig'))
    server = data.get('ServerState') or {}
    state = server.get('State') or {}
    name = (state.get('Identity') or {}).get('Name')
    if name != CLAN_NAME:
        sys.exit(f'ERRO: o arquivo é da aliança {name!r}, não de {CLAN_NAME!r}')
    last_cycle = state.get('LastCycleKey')
    if not last_cycle or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', last_cycle):
        sys.exit('ERRO: LastCycleKey ausente no arquivo; não dá para saber quais semanas estão encerradas')
    weeks, skipped = {}, set()
    for member in server.get('Members') or []:
        player = display_name((member.get('PlayerInfo') or {}).get('Name', '?'))
        for period in (member.get('TimePeriodState') or {}).get('TimePeriodList') or []:
            key = period.get('Key')
            if not key or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', key):
                continue
            if key > last_cycle:
                skipped.add(key)
                continue
            cube = int(period.get('CubePoints') or 0)
            bounty = int(period.get('BountyPoints') or 0)
            weeks.setdefault(key, []).append([player, cube, bounty])
    for key, rows in weeks.items():
        rows.sort(key=lambda r: (-(r[1] + r[2]), -r[2], r[0].casefold()))
    return weeks, last_cycle, sorted(skipped), state.get('TimeUpdated')


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    dry = '--dry-run' in sys.argv
    if len(args) != 2:
        sys.exit(__doc__)
    clan_path, html_path = args
    clan_weeks, last_cycle, skipped, updated = load_clan(clan_path)

    html = open(html_path, encoding='utf-8').read()
    m = DATA_RE.search(html)
    if not m:
        sys.exit('ERRO: bloco de dados <script id="dados"> não encontrado no HTML')
    weeks = json.loads(m.group(2))
    by_date = {w['d']: w for w in weeks}

    report = []
    for key in sorted(clan_weeks):
        rows = clan_weeks[key]
        old = by_date.get(key)
        if old is None:
            weeks.append({'m': key[:7], 'd': key, 'full': True, 'r': rows})
            report.append((key, 'nova', len(rows), None))
            continue
        warn = None
        if not old.get('full'):
            old_top = [r[0] for r in old['r'][:3]]
            new_top = [r[0] for r in rows[:3]]
            if old_top != new_top:
                warn = f'Top 3 do banner {old_top} difere do arquivo {new_top}'
        if old.get('full') and old['r'] == rows:
            report.append((key, 'sem mudança', len(rows), None))
            continue
        status = 'completada' if not old.get('full') else 'atualizada'
        old['r'] = rows
        old['full'] = True
        report.append((key, status, len(rows), warn))

    weeks.sort(key=lambda w: w['d'])
    ordered = []
    for w in weeks:  # ordem fixa das chaves para diffs limpos
        o = {'m': w['m'], 'd': w['d']}
        if w.get('note'):
            o['note'] = w['note']
        if w.get('full'):
            o['full'] = True
        o['r'] = w['r']
        ordered.append(o)
    text = json.dumps(ordered, ensure_ascii=False, separators=(',', ':'))
    text = text.replace('<', '\\u003c').replace('},{"m"', '},\n{"m"')
    new_html = html[:m.start(2)] + text + html[m.end(2):]

    br = lambda d: date.fromisoformat(d).strftime('%d/%m/%Y')
    print(f'Aliança: {CLAN_NAME} · última semana encerrada no arquivo: {br(last_cycle)} · dados do servidor de {updated}')
    if skipped:
        print('Em andamento (não gravada): ' + ', '.join(br(k) for k in skipped))
    for key, status, n, warn in report:
        print(f'- {br(key)}: {status}, {n} jogadores' + (f'  [aviso: {warn}]' if warn else ''))
    changed = new_html != html
    print('HTML alterado' if changed else 'HTML sem alterações')
    if changed and not dry:
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(new_html)


if __name__ == '__main__':
    main()
