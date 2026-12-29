#!/usr/bin/env python3
"""
月替えの自動更新（GitHub Actions から毎日呼ばれる）

今月（日本時間）とHPの表記を比べ、違っていれば
  1. index.html のキャンペーンの月・期間・締切を今月に差し替える
  2. campaign-YYYYMM.html / staff-guide-YYYYMM.html をベースから作る
  3. sitemap.xml のトップの lastmod を今日にする
同じ月なら何も変わらない（毎日走っても安全）。欠けたページは作り直す。

★想定と違う形を見つけたら、何も書かずに終了コード1で止まる。
  HPの文面を変えて件数が変わったら、下の EXPECT を直す。

使い方:
  python3 _auto/roll-month.py            今月に合わせる
  python3 _auto/roll-month.py 202701     月を指定（確認用）
"""
import sys, os, re, calendar, datetime, json

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
AUTO = os.path.dirname(os.path.abspath(__file__))
WEEK = ['月', '火', '水', '木', '金', '土', '日']

def target():
    a = [x for x in sys.argv[1:] if re.fullmatch(r'20\d{4}', x)]
    if a:
        return int(a[0][:4]), int(a[0][4:])
    t = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    return t.year, t.month

def rd(p): return open(os.path.join(ROOT, p), encoding='utf-8').read()
def wr(p, s):
    dst = os.path.join(ROOT, p)
    tmp = dst + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(s)
    os.replace(tmp, dst)

def roll_index(s, y, m, last):
    # (パターン, 置換後, 想定件数)。件数は 2026-12 の本番で実測した値。
    EXPECT = [
        (r'20\d{2}年\d{1,2}月1日〜\d{1,2}月\d{1,2}日', f'{y}年{m}月1日〜{m}月{last}日', 3),
        (r'〜\d{1,2}/\d{1,2}', f'〜{m}/{last}', 4),
        (r'先着3名・20\d{2}年\d{1,2}月', f'先着3名・{y}年{m}月', 1),
        (r'\d{1,2}月のご入会', f'{m}月のご入会', 2),
    ]
    for pat, rep, n in EXPECT:
        c = len(re.findall(pat, s))
        if c != n:
            sys.exit(f'止めました: index.html の「{pat}」が{c}件（想定{n}件）。HPの文面が変わった可能性。EXPECT を見直してください')
        s = re.sub(pat, rep, s)
    return s

def pick_base(name, ym):
    """campaign-base-YYYYMM.html のうち、対象月までに効いている一番新しい版を使う。
    無ければ campaign-base.html。条件を変える月の版を先に置いておけば、その月から切り替わる"""
    stem = name[:-5]
    vers = sorted(f for f in os.listdir(AUTO)
                  if re.fullmatch(re.escape(stem) + r'-(20\d{4})\.html', f) and f[-11:-5] <= ym)
    return vers[-1] if vers else name

def scheduled_edits(y, m):
    """hp-edit-YYYYMM.json（対象月までに効くもの）の書き換えを返す。
    old が想定件数あれば置き換え、old が無く new があれば済み、それ以外は止める"""
    ym = f'{y}{m:02d}'
    out = []
    for f in sorted(os.listdir(AUTO)):
        mm = re.fullmatch(r'hp-edit-(20\d{4})\.json', f)
        if mm and mm.group(1) <= ym:
            out += json.load(open(os.path.join(AUTO, f), encoding='utf-8'))['edits']
    return out

def apply_edits(path, s, edits):
    for e in edits:
        if e['file'] != path:
            continue
        c = s.count(e['old'])
        if c == e['n']:
            s = s.replace(e['old'], e['new'])
        elif c == 0 and e['new'] in s:
            pass
        else:
            sys.exit(f'止めました: {path} の予約の書き換え「{e["old"][:30]}…」が{c}件（想定{e["n"]}件）')
    return s

def build_campaign(y, m, last):
    ym = f'{y}{m:02d}'
    vals = {'{{Y}}': str(y), '{{M}}': str(m), '{{YM}}': ym, '{{D1}}': '1', '{{D2}}': str(last),
            '{{W1}}': WEEK[calendar.weekday(y, m, 1)], '{{W2}}': WEEK[calendar.weekday(y, m, last)]}
    out = []
    for base, dst in [('campaign-base.html', f'campaign-{ym}.html'),
                      ('staff-guide-base.html', f'staff-guide-{ym}.html')]:
        s = open(os.path.join(AUTO, pick_base(base, ym)), encoding='utf-8').read()
        for k, v in vals.items():
            s = s.replace(k, v)
        if re.search(r'\{\{[A-Z0-9]+\}\}', s):
            sys.exit(f'止めました: {dst} にプレースホルダが残りました')
        months = set(int(x) for x in re.findall(r'(\d{1,2})月', s))
        if months != {m}:
            sys.exit(f'止めました: {dst} に {m}月以外の月があります: {sorted(months)}')
        out.append((dst, s))
    return out

def main():
    # 毎回「今月のあるべき姿」を作り、違うファイルだけ書く。
    # 同じ月なら何も変わらない。キャンペーンページが欠けていれば作り直す。
    y, m = target()
    last = calendar.monthrange(y, m)[1]
    idx = rd('index.html')
    want = {'index.html': roll_index(apply_edits('index.html', idx, scheduled_edits(y, m)), y, m, last)}
    for dst, s in build_campaign(y, m, last):
        want[dst] = s
    if want['index.html'] != idx:
        # トップが変わる日だけ lastmod を今日に（毎日は変えない）
        sm = rd('sitemap.xml')
        pat = r'(<loc>https://tokowaka-gym.com/</loc><lastmod>)\d{4}-\d{2}-\d{2}(</lastmod>)'
        if len(re.findall(pat, sm)) != 1:
            sys.exit('止めました: sitemap.xml のトップの lastmod が見つかりません')
        today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date()
        want['sitemap.xml'] = re.sub(pat, rf'\g<1>{today}\g<2>', sm)
    changed = [p for p, s in want.items()
               if not os.path.exists(os.path.join(ROOT, p)) or rd(p) != s]
    # 全部そろってから書く（途中で止まったら何も書かない）
    for p in changed:
        wr(p, want[p])
    print(f'{y}年{m}月: ' + ('更新 ' + ' / '.join(changed) if changed else '既に今月の表記。何もしません'))

if __name__ == '__main__':
    main()
