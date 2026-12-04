# Trying PeterPiper on a Mac - a 15-minute check

PeterPiper is written and tried out on Windows. Before a release, GitHub runs the
automatic tests on two Macs (Apple chip and Intel). This page is for the part only a
person can do: looking at the screen and using the mouse. Please write down anything
that looks wrong (a photo of the screen is perfect).

Needs: a Mac with macOS 14 or newer, the internet for the first start, one small `.nd2`
movie.

## 1. Install (about 5 minutes the first time)

1. Double-click the zip (`PeterPiperV<version>.zip`), then move the `PeterPiper` folder to your
   Documents folder (not a network drive, not iCloud).
2. Right-click `PeterPiper.command` > **Open** > **Open**. On newer macOS: *System
   Settings > Privacy & Security > Open Anyway*.
3. A Terminal window installs what is needed, then PeterPiper opens.

- [ ] It installed without an error and the window *Who is using PeterPiper?* opened.
- [ ] A **PeterPiper** app is now in Applications and on the Desktop, and it starts
      PeterPiper too.

## 2. One movie, start to end

1. Pick your name, then **Analyse movies** and choose the `.nd2` file.
2. **Draw**: choose a background square, press **Auto-detect**.
3. Press **Track ... cells**, then **Next** to the graphs, then **Export**.

- [ ] The picture of the cells is sharp and the outlines sit on the cells.
- [ ] No text is cut off and no button is too small to read (try the window at its
      smallest size as well).
- [ ] The Excel file opens and the numbers are there.

## 3. The mouse and the trackpad (this is what we cannot test on Windows)

- [ ] **Resize an ROI**: point at a cell's outline and scroll. With a mouse wheel: one
      notch = a little bigger or smaller. With the **trackpad** (two fingers): does it
      grow gently, or jump? Which direction makes it bigger?
- [ ] **Brightness bar**: scroll over it. Does it move in small steps?
- [ ] **Zoom the picture**: scroll over the picture with no cell under the pointer.
- [ ] Menus and hover tips say **Cmd** (not Ctrl), and **Cmd+Z** takes a change back.
- [ ] Choosing several movies at once works with **Cmd-click** and **Shift-click**.

## 4. Coming back

1. Close PeterPiper and open it again from Applications.

- [ ] Your name, your settings and the movie under **Recent analyses** are still there.
- [ ] Opening the movie from **Recent analyses** brings back the outlines and the traces.
- [ ] If this Mac used an older PeterPiper (also the old `.dmg` app): the earlier runs
      and settings are all there, and PeterPiper offered to move the old app to the Trash.

## 5. If something went wrong

- An error window from PeterPiper: press **Show Details...**, and send a photo or the
  text, with what you did just before.
- PeterPiper did not start at all: send the text of the Terminal window that opened.
