# UI mocks

Five static mocks of the game screen. Each has the same elements as the real game, in a different design:

1. `1-command-center`: military HUD, olive and amber, monospace
2. `2-war-room`: paper map and ink, serif type, the panel on the left
3. `3-neon-arcade`: synthwave glow, glass panels
4. `4-swiss`: minimal, light, one accent colour, big numerals
5. `5-toy-diorama`: chunky pastel, thick outlines (neo-brutalist)

Every mock comes as `N-name.html` (open it in a browser; the tabs work), `N-name.png` (desktop, 1440×900),
`N-name-mobile.png` (iPhone-sized, first screen) and `N-name-mobile-full.png` (the whole phone page).
`python build.py` regenerates the HTML (structure in `build.py`, styles in `css_themes.py`), and
`python shots.py` regenerates the screenshots (needs Playwright).

## UX/UI practices applied to all five

- **Phone layout**: the board runs edge to edge, and the panels move to a bottom tab bar with icons and labels,
  within thumb reach, which respects the iPhone home-indicator area. Status chips get their own row.
- **Touch targets** of at least 44px (tabs, buttons, the chat field); the chat field is 16px so iOS doesn't zoom.
- **No unreadable text**: the per-tank "R3·⚡0" labels (9px before) are 10px on desktop and hidden on phones,
  where the same numbers are in the Players tab and the tank's accessible name.
- **Disabled means disabled**: actions you can't afford are greyed out and say why ("need 1 more AP"), and the Upgrade
  button is truly disabled instead of looking clickable at 0 AP.
- **Say how, not just what**: each action says how to do it ("Tap a highlighted tile").
- **Proximity**: the AP countdown has a progress bar right under the stats; actions sit under an "Actions" heading.
- **Contrast**: secondary text meets WCAG AA (4.5:1) in every theme.
- **Not colour alone**: lost HP shows as empty pips, not just fewer of them; tanks keep their letters.
- **Feedback and state**: unread badge on Chat; visible keyboard focus rings; a "Skip to the board" link.
- **Semantics**: proper tabs (`role=tab`, `aria-selected`), tanks and move tiles are buttons with spoken labels
  ("Cy, 2 of 3 HP, range 3, 0 AP, at 11,5"), one `h1`, labelled progress bar and chat field.
- **Reduced motion** is respected (the Toy theme's bobbing tank stops).
- **The panel sticks** beside the board on desktop when the page scrolls.
- Fixed in passing: the range area is now the real circular one, and your own tank's label no longer hides under its ring.
