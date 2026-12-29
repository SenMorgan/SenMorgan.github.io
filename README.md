# morgans.cz

Personal page of Arsenii Kuzin (SenMorgan), served by GitHub Pages at https://morgans.cz.

One self-contained page: plain HTML, CSS and JavaScript, no dependencies and no external requests.

## Editing

`index.html` is generated from a template that is kept outside this repository. Make changes in the template and rebuild: anything edited here by hand is overwritten by the next build. `404.html` is edited directly.

The board's date label (`MRG-PORTFOLIO Rev A · YYYY-MM`) is updated with every release. It is also part of the picture in `og.jpg`.

`BOARD_VER` in `index.html` is a hash of the template, filled in by the build. Browsers keep the finished board under it, so returning visitors get the new board after every build.

## Activity feed

The "Recent activity" block lists the latest releases, pull requests merged in other projects and new repositories. Its data is `activity.json`, a file of this site: the page reads it from its own origin, so there are still no external requests.

The workflow `.github/workflows/activity.yml` runs `.github/scripts/activity.py` once a day and commits `activity.json` only when the list changed. To run it by hand: `gh workflow run activity.yml`. If the request fails or finds nothing, the file stays as it is. The build also writes the current list into `index.html`, so the block shows without scripts and before the file has loaded.

Because the workflow commits to `main`, run `git pull --rebase` before a push. GitHub pauses scheduled workflows of a repository without activity for 60 days; the page then shows the last list until the workflow is enabled again.

## Licences

The Onest font in `fonts/` is under the SIL Open Font License 1.1, see `fonts/OFL.txt`.
