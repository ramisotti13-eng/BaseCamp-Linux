# Translating BaseCamp Linux

BaseCamp Linux ships in English and German. Every other language can be added
by one file, without any programming. Thank you for helping.

## 1. Make the file

1. Copy `lang/en.json` to `lang/<code>.json`. The code is the two-letter
   language code: `fr` for French, `es` for Spanish, `it` for Italian, `pl`
   for Polish, `pt` for Portuguese, and so on.
2. Set `"name"` at the top to the language's own name, e.g. `"Français"`.
   That is what the language menu shows.
3. Translate the texts on the right of each line. Keep the keys on the left
   as they are.

Rules for the texts:

- Keep every `{placeholder}` exactly as written: `{name}`, `{count}`,
  `{port}` and so on. The app puts the value there. You may move them
  within the sentence.
- `days` and `months` are lists: keep the same number of entries.
- Keep texts short where the English is short: buttons, tabs and key labels
  have little room. A key label on the DisplayPad breaks only at spaces, so
  a word of more than about 9 letters gets cut in the middle.
- Keep the file UTF-8 and valid JSON (a comma after every line but the last).

You do not have to translate everything at once. A text that is missing is
shown in English.

## 2. Check it

```bash
python3 tools/check_translation.py fr
```

It counts how much is translated and lists what is missing, what English does
not have (left over from an older copy), placeholders that differ, and empty
texts. When it prints only the first line, the file is fine.

## 3. Try it

Put the file into `lang/` of a source checkout and start the app from source
(`docs/BUILDING.md`), or send it to us first. Pick the language in
Settings > General > Language.

## 4. Send it

Open a pull request with the file on GitHub, or attach it to an issue titled
"Translation: <language>". Updates later work the same way: run the check
against the newest `lang/en.json`, it lists the new texts.

## What is not translated yet

- The phone page shows English or German only, depending on the phone's
  language; other languages come later.
- Plugins carry their own texts (`docs/PLUGINS.md`).
