# Publishing PeterPiper on GitHub

A step-by-step for putting this repository on GitHub, making a release people can
download, and getting a DOI to cite. Nothing here needs to be done in code.

## What the repository already has

- **The program**: `app/` (Python package `peterpiper`), `PeterPiper.bat` and `PeterPiper.command`
  (launchers and installers for Windows and Mac), `build/` (zip builder, manual builder, `set_github.py`).
- **Every validation test**: `dev_tests/` (see `CONTRIBUTING.md`).
- **Documentation**: `README.md` (the full manual; GitHub shows it on the front page),
  `README.html` (the same, for the zip), `READ ME.txt` (quick start), `CHANGELOG.md`
  (every version and every commit since V2.2).
- **For papers**: `CITATION.cff` (GitHub's *Cite this repository* button), `LICENSE` (MIT,
  Copyright (c) 2026 Peter DePaola IV).
- **GitHub extras**: `.github/ISSUE_TEMPLATE/` (bug report asks for the version and the
  Computer check; feature request), `.gitattributes` (binary files, line endings),
  `.gitignore` (test output, scratch and releases are never uploaded).
- **No microscopy data**: `dev_tests/` only names the lab's test movies by path.

## Before you upload

1. **Your e-mail is in every commit** (as the author). A public repository shows it. To hide
   it in future commits: GitHub > Settings > Emails > *Keep my email addresses private*, then
   `git config user.email <your-id>+<user>@users.noreply.github.com`.
2. **Decide public or private.** Private can be made public later.
3. **The Prism template** (`app/peterpiper/templates/PeterPiper_timecourse.prism`) holds only the
   graph look, no data.

## Upload

**A - GitHub Desktop (no command line)**

1. github.com > **New repository**: name `PeterPiper`; do **not** add a README, license or
   .gitignore (they are here already).
2. GitHub Desktop > **File > Add local repository...** > this folder > **Publish repository**.

**B - command line** (create the empty repository on github.com first)

```
git branch -M main
git remote add origin https://github.com/<your-account>/PeterPiper.git
git push -u origin main
```

With the GitHub CLI: `gh repo create PeterPiper --public --source . --push`.

## Fill in the address everywhere (one command)

```
python build/set_github.py https://github.com/<your-account>/PeterPiper
python build/md2html.py README.md README.html
git commit -am "Project address" && git push
```

This puts the address in Help > About PeterPiper, `CITATION.cff`, the manual's citation
(section 11.5) and `READ ME.txt`.

## Make a release (what people download)

1. Build and check the zip: `python build/build_zip.py --out release --unzip release`
   (it says "byte-identical to the repository" when the zip matches the code).
2. GitHub > **Releases > Draft a new release**: tag `v4.5.1`, title `PeterPiper 4.5.1`, paste the
   PeterPiper 4.5.1 part of `CHANGELOG.md`, attach `release\PeterPiperV4.5.zip` (one zip for
   Windows and Mac; the file is always named `PeterPiperV<x.y>.zip` - the folder inside it
   is always `PeterPiper`), **Publish**. That zip is the only download (4.3: there is no separate
   Mac app / `.dmg` any more). Publishing starts the *Launchers (one zip)* check
   (`.github/workflows/launchers.yml`): the zip is unpacked on Windows and on Apple-chip and
   Intel Macs, installed, self-tested, and the developer tests are run on the Macs - look at
   its Summary page before telling people about the release.
   *Check for updates* in the program reads this release list (the newest release's tag,
   notes and these files), so keep the file names in this form: installed PeterPiper 4.0 -
   4.3 take only a file named `PeterPiperV<x.y>.zip`. They unpack a newer zip as a new folder
   `PeterPiper` next to their own; PeterPiper 4.4 and newer update themselves in their folder
   (changed files replaced, files the new release no longer has removed, everything replaced
   kept in `_update_backup`).
3. Users download the zip from the release page, extract it and double-click
   `PeterPiper.bat` (Mac: `PeterPiper.command`; `READ ME.txt` says the rest).

## Get a DOI for papers (recommended)

1. zenodo.org > log in with GitHub > *GitHub* > switch the repository **on**.
2. Make the release (above). Zenodo archives it and gives a DOI (e.g. `10.5281/zenodo.1234567`).
3. `python build/set_github.py https://github.com/<your-account>/PeterPiper --doi <the DOI>`,
   rebuild the manual, commit and push. Cite the DOI and name the version.

## Each new version

1. Set `__version__` / `APP_NAME` in `app/peterpiper/__init__.py` and update `CITATION.cff`
   (version, date). 4.4: nothing is renamed any more - the folder is `PeterPiper`, the
   launchers are `PeterPiper.bat` / `PeterPiper.command` (they read the version they show
   from `__init__.py`), the packages live in `%USERPROFILE%\.PeterPiper`.
   Leave `app/requirements.txt` and `app/requirements-compatible.txt` byte for byte as they
   are (header lines included) unless the packages change: when either differs from the
   launcher's stamp, every user's next start fetches packages again (a few minutes).
   Keep the label `:crashed` in `PeterPiper.bat` and its one-line start of the program
   (an update replaces the `.bat` while it runs).
2. Make the changes; run the tests (`CONTRIBUTING.md`); update the manual's version history
   and validation; `python _work/changelog.py` (or write the CHANGELOG entry by hand).
   4.5: one part of `dev_tests/test_v40_launch.py` ("D real uv") needs a real uv on the
   computer and is skipped without it. `python dev_tests/get_real_uv.py` fetches it once
   with the launcher's own code (about 40 MB, into the git-ignored `_out/uvreal`); GitHub's
   Windows `uv` job runs that part with the uv it has just downloaded.
3. Commit, push, release as above. User profiles live in `%USERPROFILE%\PeterPiper data`, so every
   version finds them.

## What keeps "Check for updates" working (do not change these)

Every installed PeterPiper finds and takes a new version by these, so they stay as they are
in every later version:

- The release's tag is `v<x.y.z>` and it is GitHub's **latest** release (not a draft, not a
  pre-release). The program reads only `releases/latest`.
- The release carries one file named `PeterPiperV<x.y>.zip` (built by `build/build_zip.py`;
  do not rename it), and the one folder inside it is `PeterPiper`.
- In that folder: `PeterPiper.bat`, `PeterPiper.command` (the shortcuts on people's Desktops
  and in Applications point at these two names) and `app/RELEASE_FILES.txt` (the build writes
  it; an update removes old program files by it).
- No start file has a version in its name (4.5.1; the 4.4.0 and 4.5.0 zips carried two small
  stand-ins named `PeterPiperV4.3.bat` / `.command`). Every older version with an update button
  (1.1 ... 4.3) unpacks the release as a new folder `PeterPiper` and opens it: that folder
  shows ONE start file per system, whichever version a person comes from, and the new version
  then takes every older version in. Do not add files named after older versions: a 4.2 or
  4.3 still on the computer takes a never-started folder that holds `PeterPiperV4.0.bat` (and
  whose name starts with `PeterPiperV`) for an old 4.0 and offers to clear it out.
  `dev_tests/test_v45_anyversion.py` runs every released version's own code against the zip.
- Build the zip on one kind of checkout (the releases so far: Windows, `core.autocrlf=true`).
  The same text with other line endings counts as changed files - an update still works, it
  only replaces more files.
- After publishing: in an installed copy of the version before, press *Check for updates* >
  *Update now*. It must close, open again by itself and show the new version.
  `dev_tests/test_v44_onefolder.py` checks all of this with made-up releases, and runs the
  real 4.3 updater on the new zip.
