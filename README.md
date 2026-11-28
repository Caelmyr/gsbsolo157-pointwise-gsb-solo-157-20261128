# PasteBench

PasteBench reads original visible-light inspection images of small solder stencil and solder paste print coupons. A backlit stencil shows foil apertures. A reflected-light test print shows the deposited pattern on the same detector grid.

- Measure a horizontal stencil aperture ledger, the raw transmission profile, aperture pitch and opaque foil between reported openings. For every listed opening, the ledger counts consecutive measured dark foil outward from both ends on the original row, stopping at the next measured through-light pixel; a missing scan or the line end leaves that side incomplete. Switch the width comparison between the main opening width and the shorter complete side web, each judged against your required original pixel width, and save the opening actually adopted for that comparison.
- Save an original measured aperture, open the test print, and select that saved aperture in **Pad transfer check**. The tool reads only the original points within the saved opening. Set the squeegee travel direction: paste transfer is confirmed only when the exit-end original pixel (rightmost for a left-to-right stroke) is measured and reaches the existing paste brightness cutoff. Native coverage, measured bright paste pixels and paste share are still reported when that single pixel cannot certify transfer.
- Inspect projected deposit footprints, original dim sites and possible bridges across a specified pad split. Compare two test prints already at the same position and pixel spacing.
- Retain independent detector support, source images, inspection evidence, saved settings, reproducible findings and a portable evidence archive.

The SG-4 demonstration images are synthetic. This workbench measures visible optical marks in two dimensions. It cannot determine solder height, volume, internal voids, electrical continuity or production acceptance. Check equivalent orientation, registration and pixel spacing before transferring an aperture between images.

[Infineon board assembly recommendations](https://www.infineon.com/assets/row/public/packages/73/package_download/infineon-board-assembly-recommendations-general-package-en.pdf)
