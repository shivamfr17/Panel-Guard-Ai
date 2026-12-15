# Interface icon assets and attribution

Panel Guard AI uses locally bundled SVG files so the desktop interface remains visually consistent offline and in the Windows installer.

## Functional interface icons

Most navigation, tab and action icons are adapted from [Lucide](https://github.com/lucide-icons/lucide). The relevant upstream licensing notices are included in [third_party_licenses/LUCIDE_LICENSE.txt](../third_party_licenses/LUCIDE_LICENSE.txt). Lucide's main license is ISC; the included upstream notice also identifies the icons derived from Feather and their MIT notice.

## Brand marks

The GitHub, Discord and Ko-fi marks in the Overview cards are sourced from [Simple Icons](https://github.com/simple-icons/simple-icons). The upstream CC0 license and brand-use disclaimer are included in:
- [Simple Icons CC0 license](../third_party_licenses/SIMPLE_ICONS_CC0_LICENSE.txt)
- [Simple Icons brand disclaimer](../third_party_licenses/SIMPLE_ICONS_BRAND_DISCLAIMER.md)

Brand names and marks remain the property of their respective owners. Their presence identifies external destinations only; it does not imply endorsement or affiliation. Discord and Ko-fi actions remain disabled until official project URLs are configured.

## Offline and packaging behavior

All SVG files are stored in `desktop/resources/icons/`. The Windows PyInstaller build adds this directory as application data. No icon is fetched from a CDN at runtime.
