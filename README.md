# PasteBench

PasteBench reads original visible-light inspection images of small solder stencil and solder paste print coupons. A backlit stencil shows foil apertures. A reflected-light test print shows the deposited pattern on the same detector grid.

- Measure a horizontal stencil aperture ledger, the raw transmission profile, aperture pitch and opaque foil between reported openings.
- Save an original measured aperture, open the test print, and select that saved aperture in **Pad transfer check**. The tool reads only the original points within the saved opening.
- Plan a single-pass hot-plate reflow beat table on the **Reflow planning** tab. A work card holds each probe's furnace-entry actual and the per-mode (upper heat, lower heat, forced air) equilibrium actual and calibrated approach ratio. The planner picks one whole-board mode per ten-second beat, snaps each probe's approach to the nearest whole degree (0.5 rounded up), requires one continuous liquidus run under each pad's peak, a cool-down below the release temperature and the mandated closing forced-air beats. Optional top light-window and back adhesive-seat attachments are retained on the board type only when their own probe never crosses its limit; otherwise the tool names the part that must be removed and built separately.
- Transcribe the independent oven record probe by probe and beat by beat, including the entry actuals. Obscured needles stay blank and are reported as pending rather than interpolated; proven overheating or too-short continuous liquidus runs are listed with their beats. Only an oven record whose required evidence passes can be verified.
- Inspect projected deposit footprints, original dim sites and possible bridges across a specified pad split. Compare two test prints already at the same position and pixel spacing.
- Retain independent detector support, source images, inspection evidence, saved settings, reproducible findings and a portable evidence archive.

The SG-4 demonstration images are synthetic. This workbench measures visible optical marks in two dimensions. It cannot determine solder height, volume, internal voids, electrical continuity or production acceptance. Check equivalent orientation, registration and pixel spacing before transferring an aperture between images.

[Infineon board assembly recommendations](https://www.infineon.com/assets/row/public/packages/73/package_download/infineon-board-assembly-recommendations-general-package-en.pdf)
