# morgans.cz

Personal page of Arsenii Kuzin (SenMorgan), served by GitHub Pages at https://morgans.cz.

One self-contained page: plain HTML, CSS and JavaScript, no dependencies and no external requests.

## Editing

`index.html` is generated from a template that is kept outside this repository. Make changes in the template and rebuild: anything edited here by hand is overwritten by the next build. `404.html` is edited directly.

The board's date label (`MRG-PORTFOLIO Rev A · YYYY-MM`) is updated with every release. It is also part of the picture in `og.jpg`.

`BOARD_VER` in `index.html` is a hash of the template, filled in by the build. Browsers keep the finished board under it, so returning visitors get the new board after every build.

## Licences

The Onest font in `fonts/` is under the SIL Open Font License 1.1, see `fonts/OFL.txt`.
