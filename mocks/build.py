"""Generates five static UI mocks of the game screen: the same elements in five designs.

Run ``python build.py`` to write the HTML, then ``python shots.py`` for desktop and phone
screenshots. The structure and shared CSS live here; each theme's look is in css_themes.py.
"""
import css_themes as T

N, ME = 12, (7, 4)
NAMES = {"T": "Tom (you)", "E": "Eli", "A": "Ada", "C": "Cy", "D": "Dee", "B": "Bo"}
TANKS = {(7, 4): ("T", "#e11d48", 3, 0, 3), (2, 1): ("E", "#a855f7", 3, 0, 3),
         (10, 1): ("A", "#22c55e", 3, 0, 3), (11, 5): ("C", "#3b82f6", 3, 0, 2),
         (9, 9): ("D", "#f97316", 3, 0, 3), (3, 10): ("B", "#facc15", 3, 0, 1)}
MAX_HP = 3


def in_range(x, y):  # the real game's range is Euclidean (see the current board)
    return (x - ME[0]) ** 2 + (y - ME[1]) ** 2 <= 9


def tank(x, y):
    l, c, r, ap, hp = TANKS[(x, y)]
    pips = "".join(f'<s class="{"" if i < hp else "lost"}"></s>' for i in range(MAX_HP))
    me = " me" if (x, y) == ME else ""
    label = f"{NAMES[l]}, {hp} of {MAX_HP} HP, range {r}, {ap} AP, at {x},{y}"
    return (f'<button class="tank{me}" style="--c:{c}" aria-label="{label}">'
            f'<em aria-hidden="true">R{r}·⚡{ap}</em><b aria-hidden="true">{l}</b>'
            f'<u aria-hidden="true">{pips}</u></button>')


def board():
    out = ['<div class="board" role="grid" aria-label="Board, 12 by 12"><span class="corner"></span>']
    out += [f'<span class="ax">{i}</span>' for i in range(N)]
    for y in range(N):
        out.append(f'<span class="ax">{y}</span>')
        for x in range(N):
            cls = ["c", "odd" if (x + y) % 2 else ""]
            if in_range(x, y): cls.append("rng")
            mv = abs(x - ME[0]) + abs(y - ME[1]) == 1 and (x, y) not in TANKS
            if mv: cls.append("mv")
            inner = tank(x, y) if (x, y) in TANKS else (
                f'<button class="hit" aria-label="Move to {x},{y} for 1 AP"></button>' if mv else "")
            out.append(f'<div class="{" ".join(c for c in cls if c)}">{inner}</div>')
    out.append("</div>")
    return "".join(out)


ICONS = {"me": "◉", "players": "☰", "log": "≡", "chat": "✉", "jury": "⚖"}
TABS = [("me", "Me", ""), ("players", "Players", ""), ("log", "Log", ""), ("chat", "Chat", "2"), ("jury", "Jury", "")]


def tabs():
    out = []
    for i, (k, label, badge) in enumerate(TABS):
        b = f'<span class="badge" aria-label="{badge} unread">{badge}</span>' if badge else ""
        out.append(f'<button role="tab" id="tab-{k}" aria-controls="{k}" aria-selected="{str(i == 0).lower()}"'
                   f'><span class="ico" aria-hidden="true">{ICONS[k]}</span><span class="lbl">{label}</span>{b}</button>')
    return "".join(out)


def act(name, why, cost, off, button=""):
    state = ' aria-disabled="true"' if off else ""
    return (f'<li class="act{" off" if off else ""}"{state}><div><span class="an">{name}</span><small>{why}</small></div>'
            f'<span class="cost"><span class="pill">{cost}</span>{button}</span></li>')


def players():
    rows = []
    for (l, c, r, ap, hp) in TANKS.values():
        rows.append(f'<li><i class="sw" style="background:{c}">{l}</i><b>{NAMES[l]}</b>'
                    f'<span class="meta">{hp}/{MAX_HP} HP · R{r} · ⚡{ap}</span></li>')
    return "".join(rows)


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="{theme_color}"><title>Tank Tactics — {title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="{font}" rel="stylesheet">
<style>{base}{css}</style></head><body class="{cls}">
<a class="skip" href="#board">Skip to the board</a>
<header class="topbar"><a class="brand" href="#">{brand}</a>
<button class="code" aria-label="Copy game code wb6k6m"><small>GAME</small> <code>wb6k6m</code> <span aria-hidden="true">⧉</span></button>
<span class="sp"></span>
<ul class="chips" aria-label="Game status"><li class="chip">6 alive</li><li class="chip">Jury on</li><li class="chip bad">Debug ticks</li></ul>
<button class="rules" aria-haspopup="dialog">Rules</button></header>
<main class="game"><section class="stage" aria-labelledby="gname"><h1 id="gname">Friday Night War</h1>
<div id="board">{board}</div>
<p class="legend"><span><i class="k1"></i>Your range</span><span><i class="k2"></i>Tap to move (1 AP)</span><span><i class="k3"></i>Selected tank’s range</span><span class="key">R range · ⚡ AP · pips HP</span></p></section>
<aside class="side"><nav class="tabs" role="tablist" aria-label="Panels">{tabs}</nav>
<div class="panel on" id="me" role="tabpanel" aria-labelledby="tab-me">
<div class="who"><span class="dot" aria-hidden="true"></span><h2>Tom</h2><button class="ghost">Enable notifications</button></div>
<div class="stats"><div><b>3</b><span>HP</span></div><div class="apc"><b>0</b><span>AP</span></div><div><b>3</b><span>Range</span></div></div>
<div class="next"><p>Next AP in <b>9s</b></p><div class="bar" role="progressbar" aria-label="Time to next AP" aria-valuenow="1" aria-valuemin="0" aria-valuemax="10"><i style="width:10%"></i></div>
<p class="muted">Every 10 seconds (UTC) · debug fast ticks</p></div>
<h3 class="sub">Actions</h3>
<ul class="actions">
{acts}</ul>
<p class="muted help">AP builds up over time; there are no turns. Spend it whenever you like. Everything, including AP and gifts, is public.</p>
<button class="ghost">Copy your rejoin link</button></div>
<div class="panel" id="players" role="tabpanel" aria-labelledby="tab-players"><ul class="rows">{players}</ul></div>
<div class="panel" id="log" role="tabpanel" aria-labelledby="tab-log"><ul class="rows"><li><time>12:04</time>Tom moved to (7, 4)</li><li><time>12:03</time>Ada shot Cy · Cy has 2 HP</li><li><time>12:01</time>Bo gave 1 AP to Dee</li><li><time>12:00</time>Game started with 6 tanks</li></ul></div>
<div class="panel" id="chat" role="tabpanel" aria-labelledby="tab-chat"><ul class="rows"><li><b>Ada</b> truce until the third tick?</li><li><b>Bo</b> lol no</li></ul><label class="sr" for="msg">Message</label><input id="msg" placeholder="Message everyone…"></div>
<div class="panel" id="jury" role="tabpanel" aria-labelledby="tab-jury"><p class="muted">Destroyed players vote each cycle to give a living player +1 AP. Nobody has been destroyed yet.</p></div>
</aside></main>
<script>document.querySelectorAll('[role=tab]').forEach(b=>b.onclick=()=>{{document.querySelectorAll('[role=tab]').forEach(e=>e.setAttribute('aria-selected','false'));document.querySelectorAll('.panel').forEach(e=>e.classList.remove('on'));b.setAttribute('aria-selected','true');document.getElementById(b.getAttribute('aria-controls')).classList.add('on')}})</script>
</body></html>"""

ACTS = "".join([
    act("Move", "Tap a highlighted tile · need 1 more AP", "1 AP", True),
    act("Shoot", "Tap a tank in range · need 1 more AP", "1 AP", True),
    act("Give AP", "Tap a tank in range · you have no AP", "AP given", True),
    act("Give HP", "Tap a tank in range", "HP given", False),
    act("Upgrade range", "Range 3 → 4 · need 3 more AP", "3 AP", True,
        '<button class="go" disabled>Upgrade</button>'),
])

if __name__ == "__main__":
    for key, (title, font, brand, color, css) in T.THEMES.items():
        with open(f"{key}.html", "w") as f:
            f.write(PAGE.format(title=title, font=font, brand=brand, theme_color=color, css=css, base=T.BASE,
                                cls=key, board=board(), tabs=tabs(), acts=ACTS, players=players()))
        print(key)
