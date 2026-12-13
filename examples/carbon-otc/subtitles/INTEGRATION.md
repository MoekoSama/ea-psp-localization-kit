# Carbon OTC cutscene subtitle assets

## Contents

- `assets/USRDIR/video/video_00.stf` through `video_09.stf`: 13-column STF schedules regenerated from the bilingual SRT timing, retaining the original STF header and display geometry.
- `assets/USRDIR/video/video_00English.loc` through `video_09English.loc`: UTF-16LE `LOCH`/`LOCL` tables. Entry 0 is empty; entries 1 onward match each SRT cue and the generated STF string IDs.
- `test_one_cue/USRDIR/video/`: one-cue smoke patch for each video. `video_00` is the fastest test candidate.
- `bilingual/`: the original ASS and SRT files, copied unchanged for review.
- `original_stf/`: read-only originals copied for direct comparison.
- `subtitle_chars.txt`: 359 unique printable subtitle characters for `build_carbon.py --subtitle-chars`.

## Runtime contract and evidence

The decrypted Carbon BOOT binary constructs the movie subtitle resource prefix from `video_XX`, appends the selected language name, and opens `.loc`; it opens `.stf` separately. The Asia ISO has the ten PMFs and ten STF files but no movie LOCs. The supported asset names for the default English language are therefore `PSP_GAME/USRDIR/video/video_XXEnglish.loc`.

At BOOT `0x192dc0–0x192dd4`, movie setup returns early if either the LOC or parsed STF resource is missing. It passes the STF through parser `0x33e1f4`, which tokenizes 13 tab-delimited columns (`0x33e294`, `0x33e30c`). The movie renderer is created at `0x33fcf8` with `$a2=1`; that value is stored at object offset `+0x28` (`0x33fd3c`), the active flag. The movie loader opens `hud\FontBootUp.viv` and binds `HD13.mfn` before subtitle setup.

The original ISO's `PSP_GAME/USRDIR/video` directory is one 2048-byte sector. Existing records use 1482 bytes, leaving 566 bytes; each new ISO9660 LOC record is 54 bytes, so all ten records fit the existing zero padding (540 bytes total). The current `build_psp_iso.patch_psp_iso()` only replaces existing entries; the ISO integration must add these records and point each at its appended LOC extent.

## Build and validation

Run `python build_subtitles.py` from this directory. It parses all ten ASS/SRT pairs, checks text and timing agreement, checks the source STF shape, builds all matching STF/LOC pairs, and writes the one-cue smoke patch. LOCs are read back through the project's existing `build_loc.read_loc_bytes` parser.

The regenerated STF uses the PMF's `30000/1001` fps conversion from SRT timestamps. Every generated frame is rounded to the nearest frame (maximum time quantization is under half a frame). Each SRT cue ends before its corresponding MP4 ends by 6.896–16.507 seconds. The original PMF's PTS origin may differ from the supplied MP4's zero origin; PPSSPP or hardware timing is still unverified. The original STF event counts differ from the bilingual SRT cue counts; the generated schedules use one string ID per SRT cue and explicit blank IDs between cues. Test `test_one_cue` in the game before integrating the full set.

The original STF geometry is `X=32, Y=40, WIDTH=410, HEIGHT=400`, centered horizontally and vertically. With the current candidate HD13 font, all 359 printable subtitle characters are present (atlas `512x406`), and the widest subtitle line measures 357 pixels, leaving 53 pixels inside the 410-pixel width. If Y/HEIGHT are treated as top-left screen coordinates, the center is `(237, 240)` on the `480x272` PSP display, placing one-line subtitles near the lower edge. This geometry interpretation has not been confirmed in runtime.

The font pipeline should add `subtitle_chars.txt` to `HD13.mfn` in `hud/fontbootup.viv`; the movie renderer uses that font. Updating both runtime copies in `frontend/fonts/realfonts.viv` and `hud/fontbootup.viv` is already handled by the main asset builder.
