# Addons

An addon is a small extra program that a person adds to PeterPiper by hand. None
comes with PeterPiper's download, and nothing is ever added, fetched or updated
without your own click.

An addon is **a program**. It runs inside PeterPiper and may do on your computer
whatever PeterPiper may do. Add one only from someone you trust.

## Use

At the foot of the start window, click **Addons**.

| To | Do this |
|---|---|
| Add one | **Add an addon...**, choose its folder, then **Add it**. PeterPiper copies the folder; yours is not changed and can be deleted. |
| Read about one | **Read me** beside it. |
| Open one | **Open** beside it (only when the addon has a window of its own). |
| Remove one | **Remove** beside it, twice. Its folder goes to the Recycle Bin / Trash. What it kept for you stays, so adding it again brings that back. |

Addons are kept per computer, in the `Addons` folder inside PeterPiper's data
folder; every user of the computer has the same ones. What an addon keeps (for
example a collection) is kept per user.

**"Changed since you added it".** When you add an addon, PeterPiper notes a
fingerprint of its files (SHA-256 over every file's name and content). At each start
it checks them. If a file was changed, added or taken away since, the addon is
**not started** and the window says so. Remove it, or add it again if the change is
yours.

**An addon cannot spoil an analysis.** It is told what happens (a movie was opened,
a cell was added, a file was saved) and nothing else. If an addon fails, PeterPiper
goes on without it; the measurements never depend on one.

## Make one

One folder holds everything:

```
my_addon/
    addon.json     what it is
    addon.py       the entry file
    README.md      what it does, for the person who adds it
    ...            its own scripts, imported relatively:  from . import drawing
```

`addon.json`:

```json
{
  "id": "my_addon",
  "name": "My addon",
  "version": "1.0",
  "about": "One line, shown under the name",
  "author": "Who made it",
  "licence": "MIT",
  "needs": "4.5"
}
```

| Setting | Meaning |
|---|---|
| `id` | Letters a-z, digits and `_`; 2 to 30 characters; starts with a letter. Needed. |
| `name`, `version` | Shown in the Addons window. Needed. |
| `about` | One line under the name. |
| `author`, `licence` | Shown in the hover text. |
| `entry` | The entry file, if it is not `addon.py`. |
| `readme` | The Read me, if it is not the first file named `README...`. A Read me is needed. |
| `needs` | The lowest PeterPiper version it works with. An addon that needs a newer one is not started. |

A folder may hold at most 2000 files and 200 MB.

`addon.py`:

```python
def start(api):                 # needed: called once when PeterPiper starts
    api.on("saved", on_saved)

def stop(api):                  # optional: called when PeterPiper closes or the addon is removed
    pass

def open(api, parent):          # optional: gives the addon an Open button
    ...

def on_saved(nd2, path, n_cells, **more):
    ...
```

What `api` offers. This part stays the same between versions:

| | |
|---|---|
| `api.id`, `api.name`, `api.version` | The addon's own, from `addon.json`. |
| `api.folder` | Where its files are. Read them; do not write there (a changed folder is not started). |
| `api.peterpiper` | PeterPiper's version, e.g. `"4.5.1"`. |
| `api.on(event, fn)`, `api.off(event, fn)` | Listen to a happening (list below). Taken off again by itself when the addon stops. |
| `api.load()`, `api.save(dict)` | A small store of the addon's own, one per user. |
| `api.user()` | The current user's name. |
| `api.add_button(window, widget)` | Put a small button at the right end of an analysis window's bottom line. |
| `api.part(name)` | A module of PeterPiper itself, or `None`. This is PeterPiper's inside and may change between versions; check for `None`. |

Happenings an addon can listen to (always accept `**more`, so a later version may
add details):

| Event | Details | When |
|---|---|---|
| `main_window_ready` | `window` | The analysis window is open. |
| `movie_opened` | `nd2`, `window` | A movie is open in it. |
| `roi_added` | `nd2`, `manual`, `n_cells` | A cell was added (`manual=True`: by hand). |
| `roi_removed` | `nd2`, `n_cells` | A cell was removed. |
| `saved` | `nd2`, `path`, `n_cells` | SAVE wrote a file. |
| `exported` | `nd2`, `folder` | An export finished. |
| `movie_closed` | `nd2` | |
| `queue_changed` | | The list of waiting movies changed. |

Rules for a good addon: never write into a movie's folder or a result file; never
block (a listener runs inside the analysis window, so it must return at once); use
no network unless the Read me says so plainly.

An example is in the repository: `addons/charlotte`.
