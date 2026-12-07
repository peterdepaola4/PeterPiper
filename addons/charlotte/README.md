# Charlotte's Web

An addon for PeterPiper (4.5 or newer). A small game beside your work: every
movie you analyse gets its own spider's web, and the web grows with each cell you
add by hand.

It was a part of PeterPiper itself in versions 1.1 to 4.0. From 4.5 on it is an
addon: nobody gets it unless they add it.

## What it does

- **A web per movie.** Open a movie and its web starts as a few threads. Each
  cell you add by hand spins it further.
- **SAVE finishes the web.** The little creature writes one kind word into it,
  and the web goes into your **Collection**.
- **Movies of a queue wait together.** Their finished webs sit in "This batch"
  until every movie of the queue is saved, exported or skipped (or you click
  **Finish batch**). **Collect** then adds them all.
- **50 themes, three rarities.** Each web is rolled once when it starts: one of
  50 themes, and Common, Rare or Epic. Every third web you start is Rare or Epic.
- **Pictures.** **Export picture...** saves the web you are looking at as a PNG;
  **Export all...** saves your whole collection as one sheet. A file that is
  already there is never written over.

## What it does not do

- It never reads, changes or writes your analysis: no ROI, no measurement, no
  result file. It only hears that a cell was added, a movie was saved and so on.
- It uses no network and loads no pictures: every web is drawn by the code here.
- It keeps one small file per user, in that user's own PeterPiper folder: the
  webs (random seeds, theme, the movie's name, the date, how many cells you added
  by hand, the kind word) and where its window was.

## Add it

1. Get this folder (`addons/charlotte`) from the PeterPiper repository on
   GitHub: **Code > Download ZIP**, then unzip it.
2. Start PeterPiper. At the foot of the start window click **Addons**.
3. Click **Add an addon...**, choose the `charlotte` folder, then **Add it**.

PeterPiper copies the folder into its own Addons folder; the one you downloaded
is not changed and can be deleted.

## Use it

- In the analysis window: the pink **Charlotte's Web** button at the right end
  of the bottom line, or **View > Charlotte's Web**.
- From the start window: **Addons**, then **Open** beside Charlotte's Web.

If you collected webs with PeterPiper 1.1 to 4.0, they are there again the first
time you open it. That older file is only read, never changed.

## Remove it

**Addons**, then **Remove** beside Charlotte's Web (click twice). Its folder
goes to the Recycle Bin / Trash. Your webs are kept, so adding it again later
brings them back.

## The files

| File | What it is |
|---|---|
| `addon.json` | name, version and the entry file, for PeterPiper |
| `addon.py` | the entry file: start, stop, open |
| `host.py` | the addon's one link to PeterPiper |
| `web.py` | the game: the window, the collection, the rules |
| `draw.py` | how each web and creature is drawn |
| `themes.py` | the 50 themes |
| `words.py` | the kind words |

Nothing is taken from the book beyond the name and a few short kind words
written into a web, as a light homage.

## Licence

MIT, the same as PeterPiper.
