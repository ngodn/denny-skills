# Wording on screens

Every string is what a finished, shipped app would show in that place. A developer's first draft explains the situation to a friend; a finished app names the state or the action. Owners spot the difference on sight and read it as amateur work, so do this pass on every string before the first release, not after a complaint.

## The finished-app test

Take each string and ask what the big apps of its kind print there. Use that term. When the draft is a clause with a subject and a verb ("The file is gone"), the finished form is usually a state ("File not found") or a verb ("Resume").

| Place | First draft | Finished app |
|---|---|---|
| Buttons | Go on; Try again; Keep (beside Remove); Start over | Resume; Retry; Cancel; Reset |
| Game or document menu | Save here; Saves; Go back to the start | Save game; Load game; Restart |
| Progress | Waiting for the one before; Getting picture; Looking in Photos | Queued; Loading image; Loading Photos |
| Kept offline | On this phone; Keep on this phone | Downloaded; Download |
| Errors | The PC does not answer; X did not open; Not saved: the disk is full | PC is not responding; Could not open X; Could not save. Storage is full |
| Missing | This folder is gone; Nothing found | Folder not found; No results |
| Damage, limits | Broken file; Read only here; Packed in a way we can't read | Corrupted file; Read-only folder; Unsupported format |
| Destructive | Delete for good?; Drop all changes? | Delete permanently?; Discard all changes? |
| Tool hints | Touch a colour in the picture; Drag over what to hide | Tap a colour; Drag to redact |
| Details | Changed; Leads to; Folder not known | Modified; Target; Unknown location |

## Rules

- **Errors:** "Could not <verb> <thing>", then the cause or the step that fixes it, in one or two short sentences.
- **A destructive button names its action** (Delete, Remove, Reset, Discard) and the other button is Cancel. When a recoverable and a permanent choice stand side by side, both say which they are: "Move to Trash" and "Delete permanently".
- **One term per thing across every app of a suite:** image or photo, storage or space, sign in or log in. Named places keep their capital (Trash, Downloads).
- **Full stops** only where a text has two or more sentences. Labels, toasts and single-line states carry none.
- **A label promises behaviour.** "Auto" means it happens with nothing pressed; "Undo" restores everything; "Offline" works without the network. When code does less than its word, change the code, since the owner asked for the word.
- **A clone uses the words of the original** ("Delete for everyone", "Follow back").
- **Fit decides between two correct terms:** the shorter one wins over a cut-off or shrunk label. Check the longest string in every orientation.
- **Tests that quote a string change with it.** Search the tests for the old text.

## A pass over an existing product

Inventory every literal that reaches the screen (`copy_check.py` finds the worst, not all), change it app by app, and keep a table `before | after | where` that the lead reads in full. Say in the report which apps are not done. Leave log lines, protocol words and developer-only errors alone. Good wording stays as it is.
