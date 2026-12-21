# Requirements pictures

Twelve variants, light and dark, all from the 12U technology demonstrator's own run (`v6/site/designs/n4-techdemo.json`).

- `words`: the sentence with the words the tool used underlined. `with_what_it_read` adds the six requirements it
  set from them; the two grey ones are assumptions, which the tool marks as assumed.
- `one_sentence_to_checks`: 1 sentence, 25 requirements, 95 checks, 61 pass, 4 fail.
- `every_check`: one dot per check. Green pass, yellow estimate, orange estimate with a concern, red fail, open ring
  not proven or not checked. No text.
- `checks_by_stage`: the same dots in the tool's seven stages, with and without the stage names.

The other 30 checks are neither pass nor fail: 12 unproven, 12 not checked, 4 estimates, 2 estimates with a concern.
The reader is fixed patterns, not a model: it underlines what it matched, nothing more.
