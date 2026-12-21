## What it does

`app-theming` is a theme system where every theme stays readable, whoever made it. A theme is data, never CSS: three colour seeds (paper, ink, accent) and a short list of named options. Code derives every colour in OKLCH and solves lightness against the WCAG ratio of the colour actually painted, so a theme from a user or an AI cannot fail contrast.

## When to reach for it

Type `/app-theming`, or the agent reaches for it automatically when adding themes, dark mode, a palette or brand colours, a theme picker, AI-generated themes, or when checking the contrast of an existing palette. General contrast, focus and keyboard rules live in `antislop-human`.

## The floors

Body text holds 7:1 on every ground, muted and accent text 4.5:1, controls and focus rings 3:1, and colours that must be told apart (categories, warning and error, accent and error) keep a minimum OKLab distance. Status hues move away when an accent sits too close, so a pink theme still has an error that reads as an error. Unit tests check the table over every built-in theme in both modes and a few thousand random specs.

## The tool

`scripts/theme_check.py check theme.json` checks a finished palette against such a table (contrast pairs and distance groups) and exits 1 on any failure; `ratio` and `distance` check one pair.

## Common questions

**Why not let the AI write the CSS?**

Because then nothing guarantees the result is readable, and the app's style rules can be bypassed. The model returns a spec; the same code that derives the built-in themes derives and checks it.

**How do I keep a pink theme from looking cheap?**

Low-chroma dusty grounds with a dark ink doing the heavy work, or white and black with one cool pink used once. Keep away from pink gradients, glow, neon over large areas and wedding-style blush and gold.

## It's working if

- No theme in the picker, built in or saved from chat, has ever produced an unreadable screen.
- Switching theme moves nothing on the page except what the theme's own type changes.

## Where it fits

`app-theming` is **one slice of [building-apps](./building-apps.md)**, which reaches for it during the build and names it in the brief of any lane working on that slice. It can also be used on its own when reviewing an existing app. For the whole map, [ask-denny](./ask-denny.md) routes you.
