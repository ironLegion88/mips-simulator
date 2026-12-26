---
name: Opcodile
description: A MIPS editor and debugger drawn the way the textbook draws the processor, but live.
colors:
  paper: "#F6F7F5"
  sheet: "#FCFCFB"
  ink: "#1B1F24"
  ink-2: "#454C57"
  ink-3: "#5D646F"
  rule: "#DCE0E5"
  rule-2: "#C3CAD3"
  edge: "#7C8490"
  figure: "#E6EAEF"
  figure-ink: "#656C77"
  wire-idle: "#BEC5CE"
  plate: "#23408E"
  plate-2: "#1C3474"
  plate-ink: "#E9EEF9"
  plate-ink-2: "#B9C6E6"
  control: "#2B59C3"
  control-tint: "rgba(43, 89, 195, 0.09)"
  highlight: "#FFE45C"
  highlight-line: "rgba(255, 228, 92, 0.72)"
  correction: "#BE3428"
  correction-tint: "rgba(190, 52, 40, 0.09)"
  focus: "#2B59C3"
  settle: "rgba(43, 89, 195, 0.28)"
  night-paper: "#14171C"
  night-sheet: "#181C22"
  night-ink: "#E6E9EE"
  night-ink-2: "#B4BBC6"
  night-ink-3: "#8C94A1"
  night-rule: "#2A3038"
  night-rule-2: "#3A424D"
  night-edge: "#68717E"
  night-figure: "#20252D"
  night-figure-ink: "#8C94A1"
  night-wire-idle: "#3E4652"
  night-plate: "#192C5E"
  night-plate-2: "#13234C"
  night-plate-ink: "#DCE4F7"
  night-plate-ink-2: "#9FB0D8"
  night-control: "#82A4F2"
  night-control-tint: "rgba(130, 164, 242, 0.12)"
  night-highlight: "#FFD94A"
  night-highlight-line: "rgba(255, 217, 74, 0.22)"
  night-correction: "#FF7D6E"
  night-correction-tint: "rgba(255, 125, 110, 0.12)"
  night-focus: "#82A4F2"
  night-settle: "rgba(130, 164, 242, 0.3)"
typography:
  display:
    fontFamily: "Atkinson Hyperlegible Mono, ui-monospace, SFMono-Regular, Consolas, monospace"
    fontSize: "clamp(26px, 2.8vw, 40px)"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.01em"
  headline:
    fontFamily: "Atkinson Hyperlegible Next, ui-sans-serif, system-ui, Segoe UI, sans-serif"
    fontSize: "24px"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Atkinson Hyperlegible Next, ui-sans-serif, system-ui, Segoe UI, sans-serif"
    fontSize: "20px"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Atkinson Hyperlegible Next, ui-sans-serif, system-ui, Segoe UI, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.45
    fontFeature: "tnum"
  control:
    fontFamily: "Atkinson Hyperlegible Next, ui-sans-serif, system-ui, Segoe UI, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.45
  meta:
    fontFamily: "Atkinson Hyperlegible Next, ui-sans-serif, system-ui, Segoe UI, sans-serif"
    fontSize: "12.5px"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontFamily: "Atkinson Hyperlegible Next, ui-sans-serif, system-ui, Segoe UI, sans-serif"
    fontSize: "11.5px"
    fontWeight: 600
    lineHeight: 1.3
  code:
    fontFamily: "Atkinson Hyperlegible Mono, ui-monospace, SFMono-Regular, Consolas, monospace"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.45
    fontFeature: "tnum, liga 0"
  caption:
    fontFamily: "Source Serif 4, Iowan Old Style, Georgia, serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
  prose:
    fontFamily: "Source Serif 4, Iowan Old Style, Georgia, serif"
    fontSize: "16.5px"
    fontWeight: 400
    lineHeight: 1.65
  lede:
    fontFamily: "Source Serif 4, Iowan Old Style, Georgia, serif"
    fontSize: "18px"
    fontWeight: 400
    lineHeight: 1.6
rounded:
  figure: "2px"
  sm: "4px"
  md: "6px"
  lg: "8px"
  xl: "12px"
  full: "9999px"
spacing:
  hair: "2px"
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  gutter: "20px"
  xl: "24px"
  xxl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.plate}"
    textColor: "{colors.plate-ink}"
    typography: "{typography.control}"
    rounded: "{rounded.lg}"
    padding: "0 16px"
    height: "36px"
  button-primary-hover:
    backgroundColor: "{colors.plate-2}"
  button-transport:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    typography: "{typography.control}"
    rounded: "{rounded.lg}"
    padding: "0 10px"
    height: "36px"
  button-quiet:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    typography: "{typography.meta}"
    rounded: "{rounded.lg}"
    padding: "0 12px"
    height: "32px"
  input-field:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    typography: "{typography.code}"
    rounded: "{rounded.lg}"
    padding: "0 10px"
    height: "36px"
  segmented-track:
    backgroundColor: "{colors.figure}"
    rounded: "{rounded.lg}"
    padding: "2px"
  segmented-option:
    textColor: "{colors.ink-2}"
    typography: "{typography.meta}"
    rounded: "{rounded.md}"
    padding: "0 10px"
    height: "28px"
  segmented-option-selected:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
  rail:
    backgroundColor: "{colors.plate}"
    textColor: "{colors.plate-ink-2}"
    width: "76px"
  rail-item:
    textColor: "{colors.plate-ink-2}"
    typography: "{typography.label}"
    rounded: "{rounded.xl}"
    width: "62px"
    padding: "8px 0"
  rail-item-active:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.control}"
  top-bar:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    padding: "10px 20px"
  inspector-tab:
    textColor: "{colors.ink-2}"
    typography: "{typography.control}"
    height: "40px"
    padding: "0 12px"
  pc-chip:
    backgroundColor: "{colors.highlight}"
    textColor: "{colors.ink}"
    typography: "{typography.code}"
    rounded: "{rounded.md}"
    height: "32px"
    padding: "0 10px"
  table-row:
    textColor: "{colors.ink}"
    typography: "{typography.code}"
    padding: "4px 12px"
  table-row-changed:
    backgroundColor: "{colors.control-tint}"
  table-row-pc:
    backgroundColor: "{colors.highlight}"
  figure-unit:
    backgroundColor: "{colors.figure}"
    textColor: "{colors.ink}"
    rounded: "{rounded.figure}"
  figure-unit-idle:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.figure-ink}"
  figure-unit-control:
    backgroundColor: "{colors.control-tint}"
    textColor: "{colors.control}"
---

# Design System: Opcodile

## Overview

**Creative North Star: "The Textbook Plate"**

The processor is shown the way the architecture textbook draws it, but live. Every step redraws a captioned figure of the single-cycle datapath for the instruction at the PC, and every panel around it is set like a printed page: paper ground, ink type, hairline rules, numbered figures and tables with serif captions. The shell is the book's binding: a plate-blue rail and a quiet paper top bar carrying the transport. The night plate inverts the page to an ink ground and keeps every role.

Density is that of a well-set reference table: 14px body, 13px controls, mono values with tabular figures, rows 28 to 32px tall, divided by 1px rules rather than boxed in cards. Hierarchy comes from scale, not chrome: the next instruction is set at display size in mono and everything else steps down from it. Nothing disappears: a changed value prints over its old value struck through, a rewound step stays visible, a stall is drawn as long as it lasted.

The world rejects the category default, a dark editor clone tiled with a wall of panels. Depth is never faked: no decorative shadows, no decorative gradients, no glow.

**Key Characteristics:**
- Paper and ink, with three reserved colours that each mean exactly one family of things.
- Three faces with fixed jobs: Atkinson Hyperlegible Next for interface, Atkinson Hyperlegible Mono for code and values, Source Serif 4 for captions and reading prose.
- Hairline-ruled tables, never cards; numbered "Figure n." captions, and "Table n." on the Profile page.
- The live datapath figure: black active wires inked in along the data direction, grey idle wiring, blue asserted control.
- Old values struck through, not erased.
- Motion is ink, not bounce: 200 to 220ms ease-out, instant under reduced motion.

## Colors

A cool paper-and-ink page with one structural blue and three reserved signal colours, each mapped to a single meaning in both themes.

### Primary
- **Plate Blue** (plate / night-plate): the binding. The mode rail and the primary action (Run, Continue, Pause, Open in Code, Send). Hover deepens to **Plate Blue Deep** (plate-2). Text on plate is **Plate Ink** (plate-ink), and resting rail items use **Plate Ink Muted** (plate-ink-2).

### Secondary
- **Control Blue** (control / night-control): the colour of control signals in the figure, and by extension of selection and live state: the active rail item's label, the active inspector tab's 2px underline, focus rings (except on the rail, where they are plate ink), the text caret, links, the running and waiting status dot, the console's waiting input border, a pipeline's current-cycle column wash, and the Control unit of the datapath. **Control Tint** (control-tint) is the wash for a value changed by the last step, the asserted Control unit, text selection and info notices. **Settle Flash** (settle / night-settle) is the stronger control wash a freshly changed row starts from before it settles to the tint.

### Tertiary
- **Highlighter Yellow** (highlight / night-highlight): the PC, and only the PC. The editor's PC line (as **Highlighter Line**, highlight-line), the PC chip above the registers, the PC row in the program-text table and the PC pointer tag in Memory. Text on yellow is always light-theme ink (#1B1F24), in both themes, whatever its colour elsewhere; on the night plate's dim Highlighter Line it is all ink.
- **Correction Red** (correction / night-correction): something went wrong or was lost. Breakpoints, assembly and runtime errors, the offline status, cache misses, and lost cycles in the pipeline (a stall block and its "held n" count, a "flushed" note). **Correction Tint** (correction-tint) fills error notices and stall blocks.

### Neutral
- **Paper** (paper): the page ground for every route and the top bar; also the fill of an idle datapath unit and the halo behind figure values.
- **Sheet** (sheet): a lifted leaf: inputs, transport buttons, the console, the selected segment, a selected memory region card.
- **Ink** (ink): body text, active wires, junction dots, the pipeline's current-cycle rule, ruled borders on selected items, stack pointer tags.
- **Ink Secondary** (ink-2): secondary text, caption text, resting tab labels.
- **Ink Tertiary** (ink-3): table headings, register numbers, metadata, struck-through old values, zero values.
- **Rule** (rule): every hairline: table rows, panel dividers, the top-bar bottom border.
- **Rule Strong** (rule-2): scrollbar thumbs, dashed outlines, tag outlines, read/write shading inside pipeline glyphs.
- **Control Edge** (edge): the border of every button and field, at least 3:1 against paper, sheet and figure grey, so a control shows where it ends.
- **Figure Grey** (figure): the fill of an active functional unit, the segmented-control track, inline code in Learn prose.
- **Figure Ink** (figure-ink): idle unit labels and signal names; idleness reads from wire weight, not faded text (it holds 4.9:1).
- **Idle Wire** (wire-idle): idle wiring, idle control stubs, idle unit outlines.

### Named Rules
**The Highlighter Rule.** Yellow marks the PC and nothing else: not a hover, not a selection, not a search match, not a "current cycle". If it is not where the processor is about to execute, it is not yellow.

**The Three Meanings Rule.** Control blue is control, selection and live state; correction red is error, breakpoint, miss and lost cycle; plate blue is structure and the primary action. A new element borrows one of these only if it means the same thing.

**The Contrast Rule.** Text holds 4.5:1 on every ground it is set on, tints included; a control's edge and the focus ring hold 3:1. `frontend/tests/unit/colours.test.ts` computes it for each pair, in both themes.

**The Night Plate Rule.** The dark theme is the same plate inverted, not a new palette: every token keeps its role and its name, lifting in lightness until it holds contrast on ink.

## Typography

**Interface Font:** Atkinson Hyperlegible Next (with ui-sans-serif, system-ui, Segoe UI)
**Code and Value Font:** Atkinson Hyperlegible Mono (with ui-monospace, SFMono-Regular, Consolas)
**Caption and Prose Font:** Source Serif 4, roman and italic (with Iowan Old Style, Georgia)

All three are self-hosted variable woff2 files in `frontend/src/fonts`, split latin and latin-ext.

**Character:** A legibility-first sans and its mono twin do the working, and a book serif does the explaining. The serif never labels a control; the sans never captions a figure.

### Hierarchy
- **Display** (mono 600, clamp(26px, 2.8vw, 40px), 1.25, -0.01em): the instruction at the PC, once per view, on Code and on Datapath. When nothing is loaded it falls back to sans 600 at clamp(22px, 2.2vw, 30px).
- **Headline** (sans 700, 24px, -0.01em): route titles (Run profile, Convert) and Learn section heads. Learn's page title alone is 34px, -0.02em.
- **Title** (sans 700, 20px, -0.01em): panel and subsection heads (Five-stage pipeline, a Memory address view, a guide's title).
- **Body** (sans 400, 14px, 1.45, tabular figures): the default. Notices run at 13.5px; the RTL line under the display instruction at 14.5px.
- **Control** (sans, 13px): buttons, the status line, inspector tabs (13.5px), file picker (mono 13px). The primary button is 600 at 13.5px.
- **Meta** (sans, 12.5px and 12px): explanatory footnotes under tables, register roles, segmented options.
- **Label** (sans 600, 11.5px; 10.5px on the phone tab bar): rail labels and table headings. Sentence case, never tracked uppercase.
- **Code** (mono, 13px; 13.5px in the console and Convert's text box, 14px in the code editor; ligatures off): registers, addresses, words, assembly. Figure values are mono 11.5px; signal names mono 11px.
- **Caption** (serif, 14px, 1.5, ink-2): every "Figure n." and "Table n." line, and empty-state explanations. The number is set in bold sans ink at 0.01em.
- **Prose** (serif, 16.5px, 1.65): Learn's reading text, at most 68 to 80ch. Example summaries and answers at 16px; the lede at 18px, 1.6.

### Named Rules
**The Three Faces Rule.** Sans for the interface, mono for anything the machine holds, serif for anything that explains. A value is never set in sans; a control is never set in serif.

**The Scale, Not Chrome Rule.** Hierarchy comes from size and weight. The PC instruction is the largest type on any workspace screen.

## Layout

The shell is a CSS grid: a 76px plate rail on the left spanning both rows, a paper top bar, and the route below. Under 768px (md) the rail leaves and becomes a six-column plate tab bar at the bottom (items at least 56px tall), and the transport wraps onto its own centred row in the top bar.

In a window less than 400px high (a phone on its side, or 400% zoom) the shell takes this narrow form at every width, with items at least 44px tall, and the top bar scrolls away with the route, so that the content can have all the height above the tab bar. The editor is then half as high as the window, which leaves room beside it to scroll the page.

The Code route splits the editor (about 46%) from a right column holding the display instruction, the compact figure with its caption, and the tabbed inspector (Registers, Stack, Data, Console, FPU, CP0). Panels are separated by 1px rules, not gutters or cards. The registers table goes two-up at 1024px (lg), split by a vertical rule. Transport buttons gain text labels at 1280px (xl).

Spacing runs on a 4px base. Panel gutters are 20px horizontally (16px on phones) and 16px vertically; groups sit 8 to 12px apart; tables pad cells 4 to 8px vertically and 12px at the outer edges. Control heights step 28, 32, 36, 40px. Reading routes cap measure: Learn prose at 68 to 80ch, wide routes at 1180 to 1600px.

On a narrow screen the datapath figure keeps a minimum width (600px compact, 720px full), scrolls sideways, fades its clipped edge with a mask, and scrolls the units the step uses into view.

## Elevation & Depth

The system is flat. Depth is conveyed by tone and rules only: paper is the ground, sheet is a leaf lying on it, figure grey is a filled unit, and a 1px rule separates everything else. There is no shadow vocabulary.

Two gradients ship, and neither is decoration: the edge mask of a figure or table that scrolls sideways (a fade to show that it goes on) and the Profile bars' 135-degree ink hatching for lost cycles, a print device. The Monaco breakpoint-on-PC glyph uses a 2px solid yellow ring drawn with box-shadow; it is a ring, not elevation.

### Named Rules
**The Printed Page Rule.** If it would not print, it does not ship: no drop shadows, no glows, no blurs, no decorative gradients. A selected thing gets a stronger border or a sheet fill, never a lift.

## Shapes

Corners are small and consistent. Controls, inputs, the console and cards are gently rounded (8px); segments, chips and the PC chip are tighter (6px); rail items and the rail logo are softer (12px); small tags 4px. Figure units are drawn nearly square (2px), like ink on a plate, except the Control ellipse, the ALU's notched trapezoid and the pill-shaped muxes. Dots for status, breakpoints and unread markers are full circles. Borders are always 1px, except the 2px active-tab underline and the 2px focus ring offset by 2px.

## Components

### Buttons
Quiet, squared, and bordered like a key on a calculator; only the primary action is filled.
- **Shape:** gently rounded (8px), 36px tall in the top bar, 32px for secondary actions, 40px in the console and Learn.
- **Primary:** plate blue fill, plate ink text, 600 weight, 16px side padding, with a leading icon (Play/Pause at 16px, stroke 2.2). One in the transport: Run, Continue, Run again or Pause. Besides it only the console's Send, which works while the program waits for input, and Learn's Open in Code, one per example.
- **Transport and secondary:** sheet fill, 1px control-edge border, ink text, 17px icons at stroke 1.8. Hover strengthens the border to ink-3 and drops the fill to paper. Disabled at 40% opacity.
- **Ghost icon buttons:** no border, ink-2 icon; hover fills with figure grey.
- **Focus:** a 2px control-blue outline at 2px offset, everywhere but on plate blue, where it is plate ink.

### Segmented Radiogroups
- **Style:** a figure-grey track (8px radius, 2px inset) holding options at 28 or 32px. Unselected options are ink-2 text on the track; the selected option is a sheet tile with a 1px control-edge ring and ink text at 600 weight.
- **Semantics:** real radio buttons under their labels in a `role="radiogroup"` (`components/ui/Segmented.tsx`), so Tab reaches the choice once and the arrow keys change it. Used for number format, precision, word/byte view, cache and conversion direction. A tab list is only for views that fill the panel below it.

### Filter Chips
Learn filters its examples by topic with a row of toggle buttons that wraps: 32px tall, fully rounded, a 1px control-edge border and ink-2 text; the chosen one is filled with ink, with paper text. They are for a filter with more options than a segmented track holds on a phone, and are the only controls with full rounds.

### Inputs / Fields
- **Style:** sheet fill, 1px control-edge border, 8px radius, 36 or 40px tall; mono for addresses and values, sans for search. Selects match.
- **Settings:** a select or a number stands under its name (12px, ink-2), in a row that wraps or in two columns (`components/ui/Fields.tsx`). A number is taken on Enter, on leaving the field and at each step of the arrow keys, not while it is typed; one that is out of range goes back to what it was, and a notice says what the field takes.
- **Focus:** the same outline as a button. The console's input while the program waits has a control-blue border and a 2px control-blue ring at 20%, focused or not.

### Navigation
- **Rail:** plate blue, 76px. Items are 62px wide, icon (20px, stroke 1.8) over an 11.5px semibold label, 12px radius. Resting items are plate-ink-2, hover lifts to plate ink on plate-2. The current mode is a paper tile with a control-blue label, as if the page shows through the binding. The theme toggle sits at the foot.
- **Top bar:** paper with a 1px bottom rule. Product name (bold 15px), a slash, the file picker in mono, a new-file icon, the centred transport, and a live status line coloured by tone (ink-2 quiet, control live with a pulsing dot, ink paused with a solid dot, correction error). The live dot pulses only when motion is allowed; under reduced motion it holds still.
- **Skip link:** the first stop of the Tab key on every route, "Skip to the content"; a sheet tile with a control edge that shows only while it has the focus.
- **Inspector tabs:** 40px text tabs on a bottom rule; the selected tab is ink 600 with a 2px control-blue underline. The arrow keys, Home and End change the tab. Console shows a control-blue dot when it has unread output or is waiting.
- **Phone:** the rail becomes a bottom tab bar on plate, same active treatment.

### Ruled Tables
The default container for machine state.
- **Style:** full-width, border-collapse, a rule above and below the block and a 1px rule under each row; no cell borders, no zebra, no card. The one table in a box is Convert's output, a sheet as high as the text box beside it, which scrolls under its headings.
- **Headings:** 11.5 to 12px sans 600 in ink-3 or ink-2, sentence case.
- **Cells:** mono 13px for values and addresses, sans 12px ink-3 for roles. Zero values dim to ink-3.
- **States:** a row changed by the last step gets the control tint, a settle flash (from the settle token to the tint over 900ms, off under reduced motion) and a semibold value with the old value struck through beneath; the PC row gets highlighter yellow.
- **Too wide for its column:** it scrolls sideways inside `components/ui/Sideways.tsx`, as the figures do: the keyboard can reach it, an edge fades where it goes on, and a line below says so.

### Captions: "Figure n." and "Table n."
Every figure, and every table of the Profile page, is numbered (but not Convert's row of bits, a reading of the selected word whose caption starts with "**Meaning.**") and captioned in the serif caption voice, the number set in bold sans ink: "**Figure 1.** slti on the single-cycle datapath..." The caption explains what the reader is looking at in a sentence or two, and tells how to read the drawing when it uses a convention. Empty states use the same caption voice.

### Struck-Through Old Values
When a step changes a register, stack word or memory word, the new value is set in ink at 600 weight and the previous value sits beside or beneath it in ink-3, 1px line-through, 400 weight, at about 11px. Flushed pipeline instructions are struck through in ink-3. Nothing is erased.

### PC Chip and Pointer Tags
The PC chip above the registers is a 32px highlighter-yellow tile (6px radius) holding "PC" in sans 600 12px and the address in mono. HI and LO sit beside it as ruled tiles that take the control tint when changed. In Memory and Stack, pointer tags are small mono labels: PC on yellow, $sp and $fp in paper on ink.

### Datapath Figure (signature)
The live single-cycle datapath, an SVG on a 940 by 440 plate, in a compact variant on Code and a full variant on Datapath.
- **Units:** active units fill figure grey with a 1.6px ink outline and 14px sans 600 labels; idle units fall back to paper fill with an idle-wire outline and figure-ink labels. The Control unit, when asserted, fills with control tint, outlined and labelled in control blue.
- **Wires:** idle wiring is drawn first in idle grey at 1.5px; active wiring is painted over it in ink at 2.6px with round joins, and junctions get 3.2px ink dots. The compact variant thickens to 2 and 3.4px and enlarges labels so they survive scaling (unit labels 20px, small labels 16.5px). Labels too long for a small unit at that size are shortened rather than shrunk: in the compact figure both adders read "+" at the full 20px label size, and "Instruction" becomes "Instr."; the full figure keeps "Add" and "Instruction".
- **Control:** control stubs are idle grey, turning control blue at 2px when the signal is asserted; signal names are mono 11px, control blue and 600 when asserted.
- **Values:** mono 11.5px in ink with a 4px paper halo so they read over wires.
- **Signature motion:** on each step the active wires ink in along the data direction (stroke-dashoffset, 220ms, cubic-bezier(0.16, 1, 0.3, 1)).

### Multi-Cycle Pipeline Diagram
A textbook multi-cycle pipeline diagram: one row per instruction (mono label), one 62px column per clock cycle, columns divided by rules.
- **Glyphs:** IM, Reg, ALU, DM and Reg (write-back) drawn as small units (42 by 24px, 2px radius) with the ALU as the notched trapezoid. A shaded right half of Reg means a register read, a shaded left half a write, a fully shaded DM a memory access, all in rule-strong.
- **Width:** as many columns as its instructions take, except that a stretch of more than 8 cycles in which nothing moves shrinks to three: its first cycle, a break under "…" and its last cycle. The break crosses all rows, so what is above each other still happens at the same time; each block that it crosses is cut by two slanted strokes with paper between them. It scrolls sideways like the datapath figure and the current cycle comes into view; the names stand beside what scrolls (228px, 128px on phones), so that every row keeps its name.
- **Stages above it:** five tiles, IF to WB, name the instruction in each stage of the highlighted cycle, under a line that says which one that is: sheet fill and a 1px rule-strong border (8px radius), dashed and in ink-3 italics when the stage is empty or holds a bubble.
- **Highlighted cycle:** the present one, or the one chosen with the slider. The column takes the control tint, its number turns ink, and an ink rule closes it on the right.
- **Cycle slider:** below the diagram, a control-blue range input between two icon buttons, with "Back to now" beside them. The stages, the highlighted column and the notes about hazards and forwarding follow it; the single-cycle figure and the registers stay at the present, and a line says so. A step brings the present back. The notes and that line come and go with the cycle, so they stand below the slider, which stays under the pointer.
- **Stages of several cycles:** length is duration. The block stretches from the column in which the instruction enters the stage to the one before the next stage, with "held n" (the cycles after the first) in mono 11px, right-aligned 7px inside its right edge. Where the instruction waits for an operand, a cache or a slow unit, the block is filled with correction tint and outlined in correction red, with the count in red at 600 weight. Where it only waits for the instruction ahead, it keeps the fill and the outline of a glyph, with the count in ink-2, so that red shows the cause and not all that stands behind it.
- **Flushes:** the instruction is struck through in ink-3, each stage it reached is drawn like an idle unit of the datapath, and a red "flushed" note follows the last one.

## Do's and Don'ts

### Do:
- **Do** keep highlighter yellow (#FFE45C, night #FFD94A) for the PC line, PC chip, PC row and PC tag only, with #1B1F24 text on it in both themes.
- **Do** use control blue for control signals, selection, focus and live state, and correction red for breakpoints, errors, misses and lost cycles.
- **Do** separate panels and rows with 1px rules (#DCE0E5, night #2A3038) and set machine state in ruled tables, not cards.
- **Do** number every figure, and every table of the Profile page, and caption it in Source Serif 4 at 14px with a bold sans "Figure n." or "Table n.".
- **Do** print a changed value over its old value, struck through in ink-3, and wash the row with the control tint.
- **Do** set every value, address and instruction in Atkinson Hyperlegible Mono with tabular figures and ligatures off.
- **Do** ink active datapath wires in 220ms ease-out (cubic-bezier(0.16, 1, 0.3, 1)) and make every animation instant under prefers-reduced-motion; gate looping animation such as the status pulse behind motion-safe.
- **Do** use `Segmented` for every segmented choice: radio buttons on a figure-grey track with a sheet tile for the selection.

### Don't:
- **Don't** use yellow for hover, selection, search hits, the current pipeline cycle or emphasis.
- **Don't** add drop shadows, glows or decorative gradients; a selected thing gets a sheet fill or an ink border.
- **Don't** put small tracked-uppercase kicker or eyebrow labels above headings; headings stand alone in sentence case.
- **Don't** fade idle datapath labels below figure-ink; idleness is carried by wire weight and paper fill.
- **Don't** tile the workspace into a wall of boxed panels or adopt the dark editor-clone look; the night plate is an inverted page, not a new palette.
- **Don't** set a control or a value in the serif, or a caption in the sans.
- **Don't** animate with bounce or overshoot.
