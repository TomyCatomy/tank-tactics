"""CSS for the mocks: BASE is the shared layout (desktop and phone) and accessibility rules;
each theme sets the design tokens (CSS variables) and adds its own flavour on top."""
G = "https://fonts.googleapis.com/css2?family={}&display=swap"

BASE = r"""
*{box-sizing:border-box;margin:0}ul{list-style:none;padding:0}
button,input{font:inherit;color:inherit}button{cursor:pointer;background:none;border:0;padding:0}
body{background:var(--bg);color:var(--fg);font:15px/1.45 var(--font);min-height:100vh;-webkit-font-smoothing:antialiased}
:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
.skip{position:absolute;left:8px;top:-60px;padding:10px 14px;background:var(--accent);color:var(--accent-fg);z-index:20}.skip:focus{top:8px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
/* top bar */
.topbar{display:flex;align-items:center;gap:12px;padding:12px 24px;position:sticky;top:0;z-index:10}
.topbar .sp{flex:1}.brand{text-decoration:none;color:inherit;white-space:nowrap}
.chips{display:flex;gap:8px}.chip{white-space:nowrap}.code,.rules{min-height:40px;white-space:nowrap}
/* layout: board first, panel beside it */
.game{display:grid;grid-template-columns:minmax(0,720px) 380px;gap:32px;justify-content:center;padding:24px 24px 48px}
.side{align-self:start;position:sticky;top:88px}
h1{margin-bottom:16px;line-height:1.1}
/* board */
.board{display:grid;grid-template-columns:20px repeat(12,1fr);gap:var(--gap,2px);width:100%}
.ax{display:grid;place-items:center;font-size:11px;color:var(--muted);font-variant-numeric:tabular-nums}
.c{position:relative;aspect-ratio:1;display:grid;place-items:center;background:var(--cell);border-radius:var(--cell-r,3px)}
.c.odd{background:var(--cell-odd,var(--cell))}.c.rng{background:var(--rng)}.c.mv{background:var(--mv);box-shadow:inset 0 0 0 2px var(--mv-line)}
.hit{position:absolute;inset:0;border-radius:inherit}.hit:hover{background:var(--mv-line);opacity:.25}
.tank{display:grid;justify-items:center;gap:2px;line-height:1;position:relative;z-index:1}
.tank b{display:grid;place-items:center;width:var(--t,30px);height:var(--t,30px);background:var(--c)}
.tank em{font-style:normal;font-size:10px;font-weight:700;white-space:nowrap;padding:0 3px;border-radius:3px;background:var(--label-bg);color:var(--label-fg)}
.tank em{position:relative;z-index:2}.tank.me{gap:6px}.tank u{display:flex;gap:2px;text-decoration:none}.tank s{width:6px;height:6px;border-radius:50%;background:var(--hp)}.tank s.lost{background:transparent;box-shadow:inset 0 0 0 1.5px var(--hp)}
.tank:hover b{transform:translateY(-1px)}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;margin-top:14px;font-size:12px;color:var(--muted)}.legend span{display:flex;align-items:center;gap:6px}
.legend i{width:12px;height:12px;border-radius:3px}.k1{background:var(--rng);box-shadow:inset 0 0 0 1px var(--muted)}.k2{background:var(--mv);box-shadow:inset 0 0 0 2px var(--mv-line)}.k3{background:var(--sel,var(--cell));box-shadow:inset 0 0 0 1px var(--muted)}
/* side panel */
.tabs{display:flex}.tabs [role=tab]{flex:1;position:relative;min-height:44px;display:flex;align-items:center;justify-content:center;gap:6px;color:var(--muted)}
.tabs [aria-selected=true]{color:var(--fg)}.ico{display:none}
.badge{min-width:18px;height:18px;padding:0 5px;border-radius:9px;background:var(--danger);color:#fff;font-size:11px;font-weight:700;display:grid;place-items:center}
.panel{display:none;padding:20px}.panel.on{display:block}
.who{display:flex;align-items:center;gap:10px;margin-bottom:16px}.who h2{flex:1;font-size:22px}.dot{width:10px;height:10px;border-radius:50%;background:#e11d48;flex:none}
.ghost{min-height:40px;padding:0 14px;font-size:13px}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.stats div{display:grid;justify-items:center;padding:12px 4px}
.stats b{font-size:32px;line-height:1.1;font-variant-numeric:tabular-nums}.stats span{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
.next{margin:12px 0 20px}.next p:first-child{font-weight:600}.next b{color:var(--accent-text,var(--accent));font-variant-numeric:tabular-nums}
.bar{height:6px;border-radius:3px;background:var(--line);margin:8px 0 6px;overflow:hidden}.bar i{display:block;height:100%;background:var(--accent)}
.muted{color:var(--muted);font-size:13px}.help{margin:16px 0 12px}
.sub{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin-bottom:6px}
.act{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 0;border-top:1px solid var(--line)}
.an{font-weight:600}.act small{display:block;font-size:13px;color:var(--muted)}.act.off .an{color:var(--muted)}
.cost{display:flex;gap:10px;align-items:center;flex:none}.pill{font-size:12px;font-weight:700;padding:3px 8px;border-radius:99px;background:var(--pill-bg);color:var(--pill-fg)}.act.off .pill{opacity:.7}
.go{min-height:40px;padding:0 16px;font-weight:700;background:var(--accent);color:var(--accent-fg)}.go:disabled{background:var(--line);color:var(--muted);cursor:not-allowed;box-shadow:none}
.rows li{display:flex;gap:10px;align-items:center;padding:12px 0;border-bottom:1px solid var(--line)}.rows .meta{margin-left:auto;color:var(--muted);font-size:13px;font-variant-numeric:tabular-nums}
.rows time{color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums;width:42px;flex:none}
.sw{width:24px;height:24px;border-radius:6px;display:grid;place-items:center;font:700 12px/1 var(--font);font-style:normal;color:#111;flex:none}
#chat input{width:100%;min-height:44px;margin-top:14px;padding:0 14px;background:var(--cell);border:1px solid var(--line);font-size:16px}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
/* phones: board edge to edge, panels in a bottom tab bar */
@media (max-width:720px){
 .topbar{flex-wrap:wrap;padding:8px 12px;gap:8px 10px}.chips{order:5;width:100%;overflow-x:auto;scrollbar-width:none}
 .brand{font-size:17px!important}.code small{display:none}.code,.rules{min-height:40px;font-size:13px}
 .game{display:block;padding:12px 10px calc(84px + env(safe-area-inset-bottom))}
 h1{font-size:22px!important;margin:0 4px 10px}
 .board{grid-template-columns:14px repeat(12,1fr);--gap:1px;padding:6px!important}.ax{font-size:9px}
 .tank em{display:none}.tank{--t:21px}.tank b{font-size:12px!important;border-width:2px!important}.tank s{width:4px;height:4px}.tank u{gap:1px}
 .legend{font-size:11px;gap:4px 12px;margin:10px 4px 0}.legend .key{display:none}
 .side{position:static;margin-top:16px;backdrop-filter:none!important;transform:none!important}
 .tabs{position:fixed;left:0;right:0;bottom:0;z-index:10;padding:6px 6px calc(6px + env(safe-area-inset-bottom))!important;gap:2px!important;margin:0!important;border:0!important;border-top:1px solid var(--line)!important;border-radius:0!important;background:var(--nav-bg)!important;box-shadow:0 -6px 20px rgba(0,0,0,.12)!important}
 .tabs [role=tab]{flex-direction:column;gap:2px;min-height:54px;font-size:11px!important;padding:0!important;border-radius:12px}
 .ico{display:block;font-size:20px;line-height:1}.badge{position:absolute;top:2px;left:calc(50% + 6px)}
 .panel{padding:16px}.stats b{font-size:26px}
}
"""

THEMES = {}

# 1 — Command Center: military HUD, olive + amber, mono
THEMES["1-command-center"] = ("Command Center", G.format("JetBrains+Mono:wght@400;600;800&family=Rajdhani:wght@600;700"),
 "◢ TANK<span style='color:#f5a623'>/</span>TACTICS", "#0d120c", r"""
body{--bg:#0a0d0a;--fg:#d4e0c4;--muted:#8aa672;--line:#2a3a22;--accent:#f5a623;--accent-fg:#0a0d0a;--focus:#f5a623;--danger:#ff5a4f;
 --cell:#0f160c;--cell-odd:#111a0e;--rng:#1f2e14;--mv:#4a3812;--mv-line:#f5a623;--hp:#ff5a4f;--label-bg:#0a0d0a;--label-fg:#f5a623;
 --pill-bg:transparent;--pill-fg:#f5a623;--nav-bg:#0d120c;--sel:#16263a;--cell-r:0;--font:'JetBrains Mono',monospace;font-size:14px;
 background-image:repeating-linear-gradient(0deg,rgba(120,255,120,.02) 0 1px,transparent 1px 3px)}
.topbar{border-bottom:1px solid var(--line);background:#0d120c}
.brand{font:700 18px Rajdhani;letter-spacing:.2em;color:#9bd24b}
.code{border:1px solid #3d5a2a;padding:0 10px;color:#9bd24b}.code small{color:var(--muted)}.code code{color:#f5a623;font-weight:800;letter-spacing:.1em}
.chip{border:1px solid #3d5a2a;padding:3px 9px;text-transform:uppercase;font-size:11px;letter-spacing:.1em}.chip.bad{border-color:#a33;color:#ff7a70}
.rules{background:#9bd24b;color:#0a0d0a;padding:0 16px;font-weight:800;text-transform:uppercase;letter-spacing:.1em;clip-path:polygon(8px 0,100% 0,calc(100% - 8px) 100%,0 100%)}
h1{font:700 24px Rajdhani;letter-spacing:.22em;text-transform:uppercase;color:#f5a623}
.board{padding:12px;background:#0b1109;border:1px solid var(--line);box-shadow:inset 0 0 60px #000}
.tank b{color:#000;font:800 15px Rajdhani;clip-path:polygon(25% 0,75% 0,100% 25%,100% 75%,75% 100%,25% 100%,0 75%,0 25%)}
.tank.me b{clip-path:none;box-shadow:0 0 0 2px #0a0d0a,0 0 0 4px #f5a623}
.side{border:1px solid var(--line);background:#0d120c}
.side:before,.side:after{content:"";position:absolute;width:14px;height:14px;border:2px solid #9bd24b}.side:before{top:-3px;left:-3px;border-right:0;border-bottom:0}.side:after{bottom:-3px;right:-3px;border-left:0;border-top:0}
.tabs{border-bottom:1px solid var(--line)}.tabs [role=tab]{text-transform:uppercase;letter-spacing:.12em;font-size:11px}.tabs [aria-selected=true]{color:#0a0d0a;background:#9bd24b;font-weight:800}
.who h2{font:700 22px Rajdhani;letter-spacing:.1em}.dot{border-radius:0;box-shadow:0 0 8px #e11d48}
.ghost{border:1px solid #3d5a2a;font-size:11px;text-transform:uppercase;letter-spacing:.08em}
.stats div{border:1px solid var(--line);background:#0a0d0a}.stats b{font:700 36px Rajdhani;color:#9bd24b}.apc b{color:#f5a623!important}
.bar{border-radius:0}.act{border-top-style:dashed}.pill{border:1px solid #f5a623;border-radius:0}
.go{text-transform:uppercase}.sw{border-radius:0}#chat input{border-radius:0}
@media(max-width:720px){.brand{letter-spacing:.06em}.code{padding:0 8px}.side:before,.side:after{display:none}.tabs [aria-selected=true]{background:transparent;color:#9bd24b;box-shadow:inset 0 2px 0 #9bd24b}}
""")

# 2 — War Room: paper map, ink, serif; the dossier sits left of the map on desktop
THEMES["2-war-room"] = ("War Room", G.format("Fraunces:opsz,wght@9..144,500;9..144,800&family=IBM+Plex+Mono:wght@500;600&family=Inter:wght@400;600"),
 "Tank Tactics", "#2b2418", r"""
body{--bg:#d9cfb8;--fg:#2b2418;--muted:#5f5236;--line:#d6cab0;--accent:#b3341f;--accent-fg:#fff;--focus:#b3341f;--danger:#b3341f;
 --cell:#efe5c8;--rng:#d4d9b4;--mv:#b9cf9e;--mv-line:#3c6e32;--hp:#b3341f;--label-bg:#fffaf0;--label-fg:#2b2418;
 --pill-bg:#f3e0d6;--pill-fg:#8f2716;--nav-bg:#fffaf0;--sel:#c8d4e0;--cell-r:0;--gap:1px;--font:Inter,sans-serif;
 background-image:radial-gradient(#c8bd9f 1px,transparent 1px);background-size:18px 18px}
.topbar{background:#2b2418;color:#f0e6cc}
.brand{font:italic 800 24px Fraunces,serif}
.code{background:#f0e6cc;color:#2b2418;padding:0 12px}.code small{opacity:.75;letter-spacing:.15em;font-size:11px}.code code{font:600 14px 'IBM Plex Mono'}
.chip{padding:3px 10px;border:1.5px solid #f0e6cc;font:600 11px 'IBM Plex Mono';text-transform:uppercase}.chip.bad{background:#b3341f;border-color:#b3341f}
.rules{border:1.5px solid #f0e6cc;padding:0 16px}
.game{grid-template-columns:360px minmax(0,720px)}.side{order:-1;background:#fffaf0;box-shadow:0 10px 30px rgba(60,45,10,.22)}
h1{font:800 36px Fraunces,serif}h1:after{content:"";display:block;height:3px;width:72px;background:#b3341f;margin-top:8px}
.board{background:#e6dbbb;padding:10px;box-shadow:0 12px 30px rgba(60,45,10,.28);border:1px solid #b9ab86}
.ax{font-family:'IBM Plex Mono'}
.tank b{border-radius:50%;color:#fff;font:800 14px Fraunces;border:2.5px solid #2b2418;box-shadow:2px 2px 0 rgba(43,36,24,.35)}
.tank.me b{box-shadow:0 0 0 2px #efe5c8,0 0 0 4.5px #b3341f}.tank em{font-family:'IBM Plex Mono';font-weight:600;box-shadow:0 0 0 1px #c8bd9f}
.tabs{background:#f5eedb;border-bottom:1px solid var(--line)}.tabs [role=tab]{font:600 15px Fraunces}.tabs [aria-selected=true]{box-shadow:inset 0 -3px 0 #b3341f;background:#fffaf0}
.who h2{font:800 26px Fraunces}
.ghost{border:1.5px solid #2b2418}
.stats div{border:1.5px solid #2b2418;background:#f5eedb}.stats b{font:800 36px Fraunces}.stats span{font-family:'IBM Plex Mono'}
.next p:first-child{font:italic 600 18px Fraunces}.pill{font-family:'IBM Plex Mono'}
.go{background:#2b2418;color:#f0e6cc}#chat input{border:1.5px solid #2b2418;background:#fff}
@media(max-width:720px){.side{box-shadow:0 4px 14px rgba(60,45,10,.18)}.tabs [role=tab]{font-size:11px!important}.tabs [aria-selected=true]{box-shadow:inset 0 3px 0 #b3341f}}
""")

# 3 — Neon Arcade: synthwave glow, glass panels
THEMES["3-neon-arcade"] = ("Neon Arcade", G.format("Orbitron:wght@600;800&family=Space+Grotesk:wght@400;500;600"),
 "TANK<span style='color:#ff2bd6'>▲</span>TACTICS", "#0b0620", r"""
body{--bg:#0b0620;--fg:#f1ecff;--muted:#a99bdb;--line:rgba(160,120,255,.22);--accent:#22f0ff;--accent-fg:#0b0620;--focus:#22f0ff;--danger:#ff2b6a;
 --cell:rgba(255,255,255,.035);--rng:rgba(34,240,255,.1);--mv:rgba(34,240,255,.28);--mv-line:#22f0ff;--hp:#ff4d7d;--label-bg:rgba(11,6,32,.85);--label-fg:#ffe14d;
 --pill-bg:rgba(255,225,77,.12);--pill-fg:#ffe14d;--nav-bg:rgba(16,9,44,.92);--sel:rgba(255,43,214,.18);--cell-r:6px;--font:'Space Grotesk',sans-serif;
 background:radial-gradient(ellipse at 50% -20%,#2a0f55,#0b0620 60%) fixed}
.topbar{background:rgba(11,6,32,.7);backdrop-filter:blur(12px);border-bottom:1px solid var(--line)}
.brand{font:800 18px Orbitron;letter-spacing:.1em;text-shadow:0 0 14px #8b5cf6}
.code{background:rgba(139,92,246,.15);border:1px solid #8b5cf6;border-radius:99px;padding:0 14px}.code small{color:var(--muted)}.code code{color:#22f0ff;font-weight:700}
.chip{padding:4px 12px;border-radius:99px;background:rgba(255,255,255,.08);font-size:12px}.chip.bad{background:rgba(255,43,106,.2);color:#ff8fab}
.rules{background:linear-gradient(90deg,#8b5cf6,#ff2bd6);padding:0 18px;border-radius:99px;font-weight:600}
h1{font:800 28px Orbitron;background:linear-gradient(90deg,#22f0ff,#ff2bd6);-webkit-background-clip:text;background-clip:text;color:transparent}
.board{padding:12px;border-radius:22px;background:#0c0722;border:1px solid rgba(139,92,246,.5);box-shadow:0 0 50px rgba(139,92,246,.25)}
.c.mv{box-shadow:0 0 12px rgba(34,240,255,.5),inset 0 0 0 1px #22f0ff}
.tank b{border-radius:9px;color:#14082e;font:800 14px Orbitron;box-shadow:0 0 14px var(--c)}
.tank.me b{box-shadow:0 0 0 2px #0c0722,0 0 0 4px #fff,0 0 22px var(--c)}
.side{background:rgba(255,255,255,.04);border:1px solid rgba(160,120,255,.3);border-radius:22px;backdrop-filter:blur(12px)}
.tabs{padding:8px;gap:4px}.tabs [role=tab]{border-radius:99px;font-size:14px}.tabs [aria-selected=true]{background:linear-gradient(90deg,#8b5cf6,#ff2bd6);font-weight:600;color:#fff}
.who h2{font:800 20px Orbitron}.dot{box-shadow:0 0 10px #e11d48}
.ghost{background:rgba(255,255,255,.06);border:1px solid rgba(160,120,255,.4);border-radius:99px}
.stats div{border-radius:16px;background:rgba(139,92,246,.12);border:1px solid rgba(139,92,246,.35)}.stats b{font:800 30px Orbitron;color:#22f0ff}
.next b{color:#ff6be0}.bar i{background:linear-gradient(90deg,#22f0ff,#ff2bd6)}
.act{padding:12px 14px;margin-bottom:8px;border:0;border-radius:14px;background:rgba(255,255,255,.04)}
.go{background:linear-gradient(90deg,#22f0ff,#8b5cf6);border-radius:99px}.go:disabled{background:rgba(255,255,255,.08)}
.sw{border-radius:7px}#chat input{border-radius:99px;background:rgba(0,0,0,.3)}
@media(max-width:720px){.brand{letter-spacing:.02em;font-size:15px!important}.code{padding:0 10px}.board{border-radius:16px}.side{border-radius:18px;backdrop-filter:none;background:#140b33}.tabs{backdrop-filter:blur(14px)}.tabs [aria-selected=true]{background:rgba(139,92,246,.3)}}
""")

# 4 — Swiss Minimal: light, one accent, big numerals
THEMES["4-swiss"] = ("Swiss Minimal", G.format("Inter+Tight:wght@500;600;800&family=Inter:wght@400;500;600"),
 "Tank Tactics<span style='color:#e64500'>.</span>", "#fafaf7", r"""
body{--bg:#fafaf7;--fg:#111;--muted:#5f5f5f;--line:#dedcd4;--accent:#e64500;--accent-fg:#fff;--accent-text:#c23a00;--focus:#e64500;--danger:#e64500;
 --cell:#efeee8;--rng:#e1dfd5;--mv:#fff;--mv-line:#111;--hp:#e64500;--label-bg:#fafaf7;--label-fg:#333;
 --pill-bg:#fbe9e1;--pill-fg:#a83200;--nav-bg:#fafaf7;--sel:#d3dce8;--cell-r:0;--gap:3px;--font:Inter,sans-serif}
.topbar{padding:16px 40px;border-bottom:1px solid #111;background:#fafaf7}
.brand{font:800 22px 'Inter Tight';letter-spacing:-.04em}
.code{font-size:13px}.code small{color:var(--muted);margin-right:4px}.code code{font:600 14px Inter;border-bottom:2px solid #e64500}
.chip{font-size:13px;color:var(--muted);display:flex;align-items:center;gap:6px}.chip:before{content:"";width:6px;height:6px;border-radius:50%;background:#111}.chip.bad{color:#c23a00}.chip.bad:before{background:#e64500}
.rules{border:1px solid #111;padding:0 18px;border-radius:99px}.rules:hover{background:#111;color:#fff}
.game{gap:64px;padding:40px 40px 64px}
h1{font:800 44px 'Inter Tight';letter-spacing:-.04em;margin-bottom:24px}
.tank b{border-radius:50%;color:#111;font:700 13px 'Inter Tight'}
.tank.me b{box-shadow:0 0 0 3px #fafaf7,0 0 0 5px #e64500}.tank em{font-weight:600}
.tabs{gap:22px;border-bottom:1px solid #111;margin-bottom:8px}.tabs [role=tab]{flex:none;font:600 15px 'Inter Tight'}.tabs [aria-selected=true]{box-shadow:inset 0 -3px 0 #e64500}
.panel{padding:20px 0}.who h2{font:800 30px 'Inter Tight';letter-spacing:-.03em}
.ghost{padding:0;text-decoration:underline;text-underline-offset:4px;font-weight:500}
.stats{gap:0;border-top:1px solid #111;border-bottom:1px solid #111}.stats div{justify-items:start;padding:16px 0}.stats div+div{border-left:1px solid var(--line);padding-left:18px}
.stats b{font:800 60px/1 'Inter Tight';letter-spacing:-.05em}.apc b{color:#e64500}
.next p:first-child{font:600 18px 'Inter Tight'}.an{font-family:'Inter Tight';font-size:16px}
.go{border-radius:99px;background:#111}.go:disabled{background:var(--line)}
.sw{border-radius:50%}#chat input{border:0;border-bottom:1px solid #111;background:none;padding:0}
@media(max-width:720px){.topbar{padding:10px 14px}.game{padding:14px 12px calc(84px + env(safe-area-inset-bottom))}.panel{padding:16px 4px}.stats b{font-size:44px}.tabs [role=tab]{flex:1}.tabs [aria-selected=true]{box-shadow:none;color:#e64500}}
""")

# 5 — Toy Diorama: neo-brutalist chunky pastel
THEMES["5-toy-diorama"] = ("Toy Diorama", G.format("Lilita+One&family=Nunito:wght@600;700;800"),
 "🪖 Tank Tactics", "#ffd9a0", r"""
body{--bg:#ffd9a0;--fg:#1b1b1b;--muted:#545454;--line:#e6dcc8;--accent:#a3e635;--accent-fg:#1b1b1b;--focus:#2563eb;--danger:#ef4444;
 --cell:#bbf7d0;--cell-odd:#a7f3d0;--rng:#fde68a;--mv:#fff;--mv-line:#1b1b1b;--hp:#dc2626;--label-bg:#fff;--label-fg:#1b1b1b;
 --pill-bg:#ffedd5;--pill-fg:#9a3412;--nav-bg:#fde047;--sel:#7dd3fc;--cell-r:9px;--font:Nunito,sans-serif;font-weight:600;
 background-image:radial-gradient(#f4b860 2px,transparent 2px);background-size:22px 22px}
.topbar{background:#ffd9a0}
.brand{font:400 24px 'Lilita One';background:#a3e635;border:3px solid #1b1b1b;padding:2px 14px;border-radius:14px;box-shadow:4px 4px 0 #1b1b1b}
.code{background:#fff;border:3px solid #1b1b1b;padding:0 12px;border-radius:12px;box-shadow:3px 3px 0 #1b1b1b}.code code{font:800 14px Nunito}.code small{color:var(--muted)}
.chip{background:#fff;border:2.5px solid #1b1b1b;padding:2px 11px;border-radius:99px;font-weight:800;font-size:12px}.chip.bad{background:#fecaca}
.rules{background:#7dd3fc;border:3px solid #1b1b1b;padding:0 16px;border-radius:12px;box-shadow:3px 3px 0 #1b1b1b;font-weight:800}
.rules:active,.go:not(:disabled):active,.ghost:active{transform:translate(3px,3px);box-shadow:none}
h1{font:400 36px 'Lilita One';text-shadow:3px 3px 0 #fff}
.board{padding:12px;background:#86efac;border:4px solid #1b1b1b;border-radius:24px;box-shadow:8px 8px 0 #1b1b1b}
.ax{font-weight:800;color:#14532d}.c.mv{box-shadow:inset 0 0 0 3px #1b1b1b}
.tank b{border-radius:11px;color:#1b1b1b;font:400 17px 'Lilita One';border:3px solid #1b1b1b;box-shadow:2px 3px 0 #1b1b1b}
.tank.me b{box-shadow:0 0 0 3px #fff,0 0 0 6px #1b1b1b;animation:bob 1.4s ease-in-out infinite}@keyframes bob{50%{transform:translateY(-3px)}}
.tank em{font-weight:800;border:1.5px solid #1b1b1b}
.side{background:#fff;border:4px solid #1b1b1b;border-radius:24px;box-shadow:8px 8px 0 #1b1b1b;overflow:hidden}
.tabs{background:#fde047;border-bottom:4px solid #1b1b1b;padding:8px;gap:6px}.tabs [role=tab]{border-radius:12px;font:400 15px 'Lilita One';color:#3f3f3f}.tabs [aria-selected=true]{background:#fff;color:#1b1b1b;box-shadow:0 0 0 3px #1b1b1b,3px 3px 0 3px #1b1b1b}
.badge{border:2px solid #1b1b1b}
.who h2{font:400 28px 'Lilita One'}.dot{width:16px;height:16px;border-radius:6px;border:3px solid #1b1b1b}
.ghost{background:#fff;border:3px solid #1b1b1b;border-radius:12px;font-weight:800;box-shadow:3px 3px 0 #1b1b1b}
.stats div{border:3px solid #1b1b1b;border-radius:16px;box-shadow:3px 3px 0 #1b1b1b}.stats div:nth-child(1){background:#fca5a5}.stats div:nth-child(2){background:#fde047}.stats div:nth-child(3){background:#7dd3fc}
.stats b{font:400 36px 'Lilita One'}.stats span{color:#1b1b1b;font-weight:800}
.bar{height:12px;border:3px solid #1b1b1b;border-radius:8px;background:#fff}.bar i{background:#a3e635}
.next p:first-child{font-weight:800;font-size:16px}.next b{color:#1b1b1b;background:#a3e635;padding:0 6px;border-radius:6px}
.act{padding:10px 12px;margin-bottom:8px;border:3px solid #1b1b1b;border-radius:14px;background:#fffbea}.act.off{background:#f5f5f4;border-style:dashed}
.go{border:3px solid #1b1b1b;border-radius:12px;box-shadow:3px 3px 0 #1b1b1b}.go:disabled{border-color:#a8a29e;box-shadow:none;background:#e7e5e4}
.sw{border:2.5px solid #1b1b1b;border-radius:7px}#chat input{border:3px solid #1b1b1b;border-radius:12px}
@media(max-width:720px){.brand{box-shadow:3px 3px 0 #1b1b1b;padding:0 10px}.board{border-width:3px;box-shadow:5px 5px 0 #1b1b1b;border-radius:18px}.side{box-shadow:5px 5px 0 #1b1b1b;border-width:3px}
 .tabs{border-top:3px solid #1b1b1b!important}.tabs [aria-selected=true]{box-shadow:0 0 0 2.5px #1b1b1b}.tank b{border-radius:7px;box-shadow:1px 2px 0 #1b1b1b}}
""")
