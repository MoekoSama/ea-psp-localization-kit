# Carbon OTC Candidate Static Review

Review date: 2026-12-03  
Candidate font: [`BD11.mfn`](../candidate/fonts/BD11.mfn)  
Wrap audit: [`wrap-audit-v7-reviewed.json`](wrap-audit-v7-reviewed.json)  
Builder/range definitions: [`build_carbon.py`](../build_carbon.py)  
Source APTs are read from `E:\deepseek-harness\nfs_psp_feasibility\carbon_otc\USRDIR\bundle\*.viv`; no source assets or candidate files were changed.

## Layout findings

- **`EventSelection.apt`** places `m_eventInfoText` at `(233, 175)` in the 480×272 PSP coordinate space. The right-side gross width is at most 247px and the vertical remainder is 97px; margins reduce the usable area. The candidate's normal 216px limit fits that panel. Its 288px full-width tier can exceed the panel by at least 41px, and seven 15px lines would exceed the remaining height. The APT placement record gives the anchor but not the text field's exact bounds or a loc-row ID, so long rows assigned to this field need a runtime check or a narrower APT-specific rule.
- **`RecruitMember.apt`** places `m_helpText0` and `m_helpText1` at `(143, 14)`. Their gross remaining width is 337px; 288px is plausible there. The field height is not exposed by the placement record.
- **`Popup.apt`** places `txtTitle` at `(132.1, 39.8)` and `txtMessage` at `(132, 69.5)`. The 156px dialog limit is conservative, but the message rectangle dimensions are not available from these object placements.
- **`SelectCar.apt`** places `txtTopSpeed`, `txtAcceleration`, and `txtHandling` at y=`3, 15, 27`: 12px pitch. Candidate BD11 glyphs for these labels are 12px high, while the font's line height is 15px. Since these are separate one-line fields, the line-height value does not add inter-field spacing, but the glyphs leave no vertical gap; verify the three labels visually.
- **`MainMenu.const`** contains `Controls_callback` and `FaqControls_callback`; source rows `main#91–93` are the matching A/B/C driving-control instructions by English text. The full front-end BD11/BD12 fonts cover them. They are outside the narrower boot/HUD corpus ranges, which is expected if this screen uses `realfonts.viv`.

The APT scan found object anchors but no reliable loc-hash-to-widget binding: the only apparent `string.idx` byte hits were common values `0000DC00`, `0000DC01`, and `000006E7`, repeated across unrelated APTs. Row-to-widget assignments below therefore use the builder's explicit corpus ranges, not a claimed APT hash mapping.

## Long text and vertical envelope

The candidate font has `line_h=15`. Nonblank wrapped-line counts from its actual BD11 advances:

| Table row | Width | Lines | Approx. text height | Review |
|---|---:|---:|---:|---|
| `main#1869` Media Center instructions | 288px | 11 | 165px | Longest main block; confirm the menu text area can show/scroll it. |
| `main#69` crew dialogue | 288px | 10 | 150px | Long story dialogue; exact widget assignment is unresolved. |
| `main#93` Config C controls | 216px | 10 | 150px | Includes the button icons; confirm help page height. |
| `main#91/#92` Config A/B controls | 216px | 8 each | 120px | Same help-page height check. |
| `main#109` Drafter instructions | 288px | 8 | 120px | Likely crew help text; field height is not encoded in placement. |
| `main#121` Brawler instructions | 288px | 7 | 105px | Last line uses 286px; fits the 288px tier but not the EventSelection panel. |
| `main#160` warning/dialog text | 156px | 5 | 75px | Fits the configured width; popup rectangle height remains unmeasured. |
| `netcore#276` registration/privacy text | 288px | 10 | 150px | Separate network screen; verify its own text area if enabled. |

Across the candidate audit, the maximum line widths are 288px (`main`/`netcore`) and 283px (`trc`); no audited line exceeds its configured budget, and the audit reports zero forbidden line starts/ends. The line-height estimates above exclude any APT top/bottom padding.

## Font coverage

These checks independently parsed the built MFNs and reproduced the builder's codepoint sets (`zh` when present, otherwise `en`):

| Font pool | Corpus selection in `build_carbon.py` | Required codepoints | Built glyph records | Missing |
|---|---|---:|---:|---:|
| Front-end BD11 | all `main` + both `trc` tables | 1,573 | 1,662 | 0 |
| Front-end BD12 | all `main` + both `trc` tables | 1,573 | 1,580 | 0 |
| Boot BD11 | both `trc`; `main#1350–2009`, `#2210–2504` | 1,027 | 1,135 | 0 |
| Boot BD12 | same boot corpus | 1,027 | 1,053 | 0 |
| HUD `nfsHudMain` | `main#210–549`, `#1130–1329`, `#1350–2009`, `#2210–2504`, rows ≤55 chars | 1,065 | 1,168 | 0 |
| HUD `nfsHudSecondary` | same race corpus | 1,065 | 1,189 | 0 |

The first main rows containing glyphs outside the boot/HUD subsets are story/career rows such as `main#7` and `main#9`. Those are not in the builder's declared boot/race ranges, and the full front-end BD11/BD12 atlases cover every main/trc row. I found no statically identified visible string that is uncovered by the font pool indicated by the current corpus ranges. A broader runtime pool mapping would be needed before treating those out-of-range rows as defects.

## Evidence boundary

The candidate's wrap audit validates glyph advances, token preservation, and LOC round trips. Static APT records expose placements, not text-field rectangles or all code-to-loc row bindings. Runtime QA should pay special attention to `EventSelection.m_eventInfoText`, the long Media Center/dialogue pages, controls pages, and the 12px-pitch car-stat labels. No emulator was launched for this review.

## Runtime-anchored follow-up

The interactive captures at `runtime-evidence/candidate-interactive/postintro.png`, `tutorial.png`, and `next_tutorial.png` confirm the C.I.S. story body occupies about x=198–460 (262px) and y=95–235. `main#87` uses a 252px budget (5px inset per side) and wraps to four observed visual rows (204/180/204/120px). `main#89` uses the same budget and wraps to three observed visual rows (216/240/226px). Both retain all source text. Row #89 retains the source emphasis of three fullwidth exclamation marks; the run itself measures 36px and the full final line 226px, so it fits without a punctuation-only line or hanging mark. The other translated repeated runs at `main#59` and `main#199` are source-matched `???` emphasis (36px each); `main#1857` is the literal source/translation `???` row (15px), not a generated wrap fragment, so it remains unchanged.

The controls page screenshot shows `main#91` Config A with its complete title and all seven actions, ending in `¾ - 后视`. The first line begins at approximately y=98, and the visible text panel ends around y=235. The approximately 15 px baseline pitch means Config A's two trailing blank slots do not prove that two additional nonblank lines would fit. The revised Config C places both shift controls on one line and removes the title spacer, leaving nine physical lines with every icon and action retained. A Config C screenshot is still needed to confirm its rendering.

The reviewed all-table audit is [`wrap-audit-v7-reviewed.json`](wrap-audit-v7-reviewed.json): 3,809 rows round-tripped; 3,636 translated rows were audited. It reports zero over-width lines, punctuation-only wrapped lines, forbidden line starts, or open punctuation at line ends. All 44 rows containing explicit English hard breaks retain matching translated break counts and blank-paragraph boundaries. Control codes, format placeholders, and button icons passed preservation checks. Three `MY CREW` rows (`main#1584`, `#1870`, `#2419`) are kept as source ASCII bytes and checked for consistent duplicate output. The observed old-save `æçè…` rendering is save-specific: the original English ISO reproduces it with the same isolated pre-v7 save; fresh v7 output correctly stores `MY CREW`.

The quit prompt `main#1958` preserves the source's explicit two-line structure. The editorial translation is `确定要退出吗？\r\n注意：未保存进度会丢失。`; at the conservative 156px dialog budget the two lines measure 84px and 144px. This avoids splitting `未保存`, which happened in the prior candidate screenshot. The only other layout exceptions are the story row placements above and compact Config C. The quit dialog has only candidate-v6 runtime evidence; its original box dimensions remain unmeasured, so 156px is conservative rather than an APT-derived exact width.

