# WorkForge visual identity

Version: 1.0.0 · Interlock / Industrial Precision

## Identity

Two engineered shapes interlock into a W. The intentional central gap is part of the signature. Favor flat geometry, restrained precision, warm copper and controlled contrast over decorative industrial imagery.

## Logo system

- **Primary dark:** copper mark and Ash wordmark; use on Obsidian or other sufficiently dark neutral backgrounds.
- **Primary light:** Ink lockup; use on Ash or white.
- Use horizontal lockups for standard product headers, stacked lockups for constrained widths, and the standalone mark for compact identification.
- Monochrome SVGs are provided for one-color applications. `wordmark-light-accent.svg` is an optional decorative alternative; the default light mark is Ink.
- Preserve all proportions, negative space, angled ends and the fixed wordmark. Do not rotate, stretch, add outlines, gradients, shadows or rearrange the two pieces.
- Minimum clear space around visible artwork: 20% of symbol height. Recommended minimum standalone symbol width: 24 CSS px; for 16 px use the dedicated favicon tile.
- Use the outlined SVG masters for final branding; use corresponding PNGs when vector assets are unsupported.

## Color

| Token | HEX | Role |
|---|---|---|
| Obsidian | #101215 | Dark base |
| Graphite | #252A32 | Secondary dark surfaces |
| Forge Copper | #EFA45B | Signature accent |
| Steel | #949CA8 | Secondary text on dark |
| Ash | #F3F4F6 | Light surface, primary text on dark |
| Ink | #181B20 | Primary mark/text on light |
| Muted | #515966 | Secondary text on light |

Copper is a brand accent, not a semantic success or warning color. Use Ink and Muted for readable text on light surfaces; check actual contrast in product UI contexts. The full palette is in [design tokens](tokens/design-tokens.json).

## Typography

- **Space Grotesk:** display, headlines and identity.
- **Inter:** body and interface typography.
- **JetBrains Mono:** code; DejaVu Sans Mono is a local fallback.
- Font binaries are not included. Wordmark and GitHub SVG artwork use outlined lettering; no local font installation is required to render them. For editable web text, install or self-host fonts separately in accordance with their licenses.

## GitHub

- README: dark/light banners, 1600 × 480 px, SVG and PNG.
- Social preview: 1280 × 640 px, PNG for upload, SVG master.
- Favicons: SVG and multi-resolution ICO plus PNG 16/32/48/64/180/192/256/512 px.
- Keep brand messaging from [messaging.md](messaging.md). Social and banner artwork must not include an unrelated software version or unsupported product claims.
- The GitHub social preview is configured separately in repository settings; storing the file does not publish it.
