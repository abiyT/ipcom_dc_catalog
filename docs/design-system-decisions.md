# DC Catalog design system: decisions (v0.1, 12 Nov 2026)

Canvas: "IPCOM DC Catalog Design System" (Design artifact). The "Design system" page has Foundations, Core components and Data-centre parts; the "Directions" page has the explorations.

## Direction and brand
- Direction B, "Control Room": dark-first Night theme for screens, plus a light Print theme for PDF elevations, QR label sheets and cable labels.
- Awash Bank brand: Blue #293896 (Pantone 2735 C), Orange #F79133 (Pantone 1375 C).
- Orange means fiber. Brand orange appears only in the logo and as the fiber media colour; green belongs to copper only. Success messages are never green.
- Blue means brand and action: identity, primary buttons, links, focus and selection.
- The reversed (white) logo is an interim recolour; it will be replaced with the bank's official reversed artwork.

## QR codes (changed 12 Nov 2026)
- One QR code per rack, not per panel: 46 in total (11 per pod, 1 per telecom room). It goes on the rack's front door. Panels have no QR code of their own.
- Scanning opens a phone rack page. It lists the rack's panels top to bottom with their positions and far ends; network racks (13 panels) fold panels into rows and add "Jump to U or panel". Scan → panel → position takes two taps.
- Label sheets print per room, for the whole site, or for selected racks. Each QR encodes the rack's permanent ID, so it keeps working after a rename.
- Updated in the PRD (FR-10, FR-11, acceptance criteria, risks), wireframes 01, 03, 04, 05, 07, 12, 16 and 17, and the canvas print-label sample.

## Night theme tokens
--bg #0B0F1C · --surface #131A2E · --raised #1C2440 · --rule #2C3658 · --ink #E8ECF7 · --muted #A1AAC4
--brand #293896 · --action #4A5BD0 · --action-hover #5C6DE0 · --focus #9AA6F5 · --danger #F2615B · --reserved #B49CFF
--fiber #F79133 / tint #2B1D12 / text #FFB673 · --copper #3CC47E / tint #0F2A1F / text #8EE8B4 · spare dashed #6B7698

## Print theme tokens
--p-paper #FFFFFF · --p-ink #111827 · --p-brand #293896 · --p-fiber #C2410C · --p-copper #15803D · --p-rule #9CA3AF

## Type
Inter (UI), JetBrains Mono (all generated labels), Noto Sans Ethiopic (fallback for Amharic text). Body is 14 px on desktop and 16 px on QR pages. Controls are 36 px on desktop and 48 px for touch.

## State encoding (never colour alone)
- Spare = dashed outline.
- Planned = media-coloured dashed outline.
- Highlighted = blue ring.
- Faulty = red with ×.
- Reserved = purple hatch.
- In use = solid ink.
- Decommissioned = struck-through text.
- Media is always written on the card (MPO-24 / UTP-6).
