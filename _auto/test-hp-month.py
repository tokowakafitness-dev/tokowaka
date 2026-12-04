#!/usr/bin/env python3
"""
トップページ（HP）のキャンペーン表記が「今月」になっているかの検査

なぜ要るか（2026-11-03 に実際に起きていた）
  月次キャンペーンページ（campaign-YYYYMM.html）は別URLを毎月作る仕組みがあるが、
  **トップページには仕組みが無い。** だから11月3日の時点で本番トップが
  「10月のご入会スペシャルキャンペーン・2026年10月1日〜10月31日」と表示し、
  同時に「ただいまキャンペーン実施中」のバッジを出していた。
  終わった期間を実施中と見せるのは有利誤認にあたる。誰も気づかなかったので検査を置く。

  ★トップは196KBの1枚もので、本番と一致する社内ファイルが無い（分岐が続いている）。
    だからテンプレ化せず、「ズレたら必ず鳴る」側で担保する。

使い方:
    python3 tools/test-hp-month.py                  最新の hotfix を今月基準で検査
    python3 tools/test-hp-month.py --live           本番を取得して検査（反映後に必須）
    python3 tools/test-hp-month.py --ym 202611      月を指定
    python3 tools/test-hp-month.py path/to.html
  落ちたら終了コード1。
"""
import sys, os, re, calendar, glob, subprocess, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
LIVE = 'https://tokowaka-gym.com/'

ng = 0
def ok(cond, msg):
    global ng
    print(('  ok  ' if cond else '  ★NG ') + msg)
    if not cond:
        ng += 1

def load(args):
    paths = [a for a in args if not a.startswith('--') and not re.fullmatch(r'20\d{4}', a)]
    if '--live' in args:
        r = subprocess.run(['curl', '-fsS', LIVE], capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f'エラー: 本番を取得できません（{LIVE}）\n{r.stderr.strip()}')
        return r.stdout, f'本番 {LIVE}'
    if paths:
        return open(paths[0], encoding='utf-8').read(), paths[0]
    cand = sorted(glob.glob(os.path.join(ROOT, 'deploy', 'index-hotfix-*.html')))
    if not cand:
        sys.exit('エラー: deploy/index-hotfix-*.html が見つかりません。--live か パス指定で実行してください')
    return open(cand[-1], encoding='utf-8').read(), os.path.relpath(cand[-1], ROOT)

def check(s, where, y, m):
    last = calendar.monthrange(y, m)[1]
    print(f'■ {where}\n  基準: {y}年{m}月（末日 {last}日）\n')

    # ① キャンペーン見出し・期間に出てくる月が今月だけか。
    #    ★CSSの 16/10・4/5・9/16 や「翌月1/3まで繰り越し」（分数）を拾わないよう、
    #      「n月」「n月n日」と、〜で結ばれた締切の「n/n」だけを見る。
    months = sorted(set(int(x) for x in re.findall(r'(\d{1,2})月(?:\d{1,2}日)?', s)))
    ok(months in ([m], []), f'「n月」はすべて {m} 月（見つかった月: {months}）')

    years = sorted(set(re.findall(r'(20\d{2})年', s)))
    ok(years in ([str(y)], []), f'「n年」はすべて {y}（見つかった年: {years}）')

    # ② 締切の「〜n/n」。10月版は「先着3名様〜10/31」「（〜10/31）」の4箇所だった。
    deadlines = re.findall(r'〜\s*(\d{1,2})/(\d{1,2})', s)
    ok(bool(deadlines), f'締切の「〜n/n」が1つ以上ある（見つかった数: {len(deadlines)}）')
    for dm, dd in deadlines:
        ok((int(dm), int(dd)) == (m, last),
           f'締切は {m}/{last}（書かれている値: {dm}/{dd}）')

    # ③ 期間の「n年n月n日〜n月n日」が今月の初日と末日を指しているか
    spans = re.findall(r'(20\d{2})年(\d{1,2})月(\d{1,2})日〜(\d{1,2})月(\d{1,2})日', s)
    ok(bool(spans), f'期間の表記がある（見つかった数: {len(spans)}）')
    for sy, sm, sd, em, ed in spans:
        ok((int(sy), int(sm), int(sd)) == (y, m, 1), f'開始は {y}年{m}月1日（実際: {sy}年{sm}月{sd}日）')
        ok((int(em), int(ed)) == (m, last), f'終了は {m}月{last}日（実際: {em}月{ed}日）')

    # ④ 「実施中」と見せているなら、上の期間が今日を含んでいなければならない。
    #    期間切れのまま実施中と出すのが、いちばん危ない壊れ方（有利誤認）。
    today = datetime.date.today()
    if re.search(r'キャンペーン実施中', s):
        inside = spans and all(
            datetime.date(int(sy), int(sm), int(sd)) <= today <= datetime.date(int(sy), int(em), int(ed))
            for sy, sm, sd, em, ed in spans)
        ok(bool(inside), f'「実施中」と出しており、期間が今日（{today}）を含んでいる')
    else:
        print('  ―   「キャンペーン実施中」の表示は無し')

if __name__ == '__main__':
    args = sys.argv[1:]
    ym = next((a for a in args if re.fullmatch(r'20\d{4}', a)), None)
    if '--ym' in args:
        i = args.index('--ym')
        ym = args[i + 1] if i + 1 < len(args) else None
    if ym:
        if not re.fullmatch(r'20\d{4}', ym):
            sys.exit(f'エラー: 年月は YYYYMM 形式（例: 202611）。受け取った値: {ym}')
        y, m = int(ym[:4]), int(ym[4:])
    else:
        t = datetime.date.today()
        y, m = t.year, t.month
    s, where = load(args)
    check(s, where, y, m)
    print('\n' + ('✅ すべて通過' if ng == 0 else f'🔴 {ng} 件が落ちています'))
    sys.exit(0 if ng == 0 else 1)
