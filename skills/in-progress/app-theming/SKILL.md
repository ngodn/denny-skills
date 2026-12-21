---
name: app-theming
description: Theme system for an app where every theme, built in or made by a user or an AI, stays readable. Use when adding themes, dark mode, a colour palette, brand colours, a theme picker, AI-generated themes, or checking contrast of an existing palette.
---

# App theming

A theme is data, never CSS. Code derives every colour from that data and enforces contrast, so no theme can be unreadable, whoever made it. Call the Skill tool with "antislop-human" for the general contrast and focus rules; this skill is the system that makes them hold for every theme at once.

## The spec

- **Three seeds**, each a hue and a chroma in OKLCH: paper, ink, accent. Cap the chroma per seed (paper low, ink lower than the accent) so a seed cannot shout.
- **Named options**, each a short enum: modes (light, dark, or one only), paper and night tone, contrast level, corners, button shape and fill, line weight, surface, depth, how the main band is drawn, type pairing (pick from a fixed list), category colours vivid or muted, and a name of at most 32 characters.
- One JSON schema for the spec, used by the web app and the server alike. The server stores specs, validates each against the schema, and caps how many a user keeps.
- Appearance (System, Light, Dark) is its own setting beside the theme. The default theme follows the device's light or dark setting.

## Deriving colours

- Work in OKLCH, map into sRGB by giving up chroma at fixed lightness and hue, and write hex.
- Solve lightness against the WCAG ratio of the colour actually painted (8-bit sRGB), never assume it from L.
- Dark form: paper and ink swap roles; saturated text, pink above all, loses chroma in the dark.
- Status colours have fixed hues (warning near 75, error near 27, ok near 145). When the accent sits within about 36 degrees of one, move that status hue away, so an orange or pink theme still has an error that reads as an error. Status always carries a word as well.
- Category colours keep their own hue (within about 14 degrees of it) and always come with an icon and a name, so colour is never the only sign.
- Apply with `style.setProperty` on the root element, which a strict CSP allows. A small script in the page head applies a stored theme before first paint; the default theme needs none.
- Fonts are self-hosted, at most two families a theme, each with a metric fallback so a switch does not move the layout, downloaded only when a theme uses them.
- Never themed: user photos, product pictures (on a white tile, because shops shoot on white), the app's icons, print (black on white).

## Floors every theme must meet

| Pair | At least |
|---|---|
| Main and body text on page, surface and subtle ground | 7:1 |
| Muted text, accent text, warning and error text, text on buttons and on the band | 4.5:1 |
| Control borders, focus ring, buttons, state dots, category colours on their ground | 3:1 |
| Any two category colours | 6 apart (OKLab x 100) |
| Warning text and error text | 7 apart |
| Accent text and error text, when the accent has colour | 7 apart and 24 degrees of hue |
| Accent and every category colour | 6 apart |

Test them in the unit tests over every built-in theme in both modes and over a few thousand random specs, since that is the space an AI can reach. Coloured fills that carry figures (a calendar day, a heat cell) get the same 4.5:1 test at their strongest shade.

`scripts/theme_check.py check theme.json` checks a finished palette against such a table: WCAG ratios and OKLab distances, exit 1 on any failure. `ratio` and `distance` check one pair. Use it on a palette from a designer or a brand guide, and on screenshots' sampled colours when the derived tokens are in doubt.

## Themes made in chat

- The user asks in the assistant ("calmer", "like this photo", "this one but darker"). The model returns a spec as structured data beside its text, never CSS, a URL or a font name; the same code derives and checks it.
- The reply shows a preview card: Preview, Apply, Cancel, and Undo once applied. Nothing changes before a tap.
- The client sends the current spec with each message, so "this one but darker" has a base.
- From a photo, the device reduces it to at most six colours with their share and sends only those, never the image.
- States: thinking, a spec that had to be corrected (say what changed), a reply with no theme, a failed request, the saved-theme limit reached.

## Picker and built-ins

- Each tile is a small piece of the app in the theme's own colours with the user's own figures, described by what it looks like ("Dusty pink, dark brown band"), not by a concept.
- Tap tries the theme on the whole app; a bar offers Put back and Keep. Nothing is stored before Keep. No pop-up, badge or announcement for new themes.
- Built-ins differ in more than hue: type, lines, corners, band and depth. Build more than the owner asked for and let them cut.
- The account holds the choice; other open pages follow through the app's live events.

## Done when

Every theme passes the floor table in unit tests, both modes; the accessibility scan runs on every screen in every theme; screenshots of each theme at phone and desktop width have been looked at; and the owner chose the default.
