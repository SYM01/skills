# Making a redacted copy for a wider audience

A redacted copy is a **separate file** (`<name>.redacted.html`) with a **manifest** (`<name>.redacted.manifest.md`) beside it. Never redact the master in place. Always re-derive the redacted copy from the current master revision.

## 1. Agree on the profile with the user first

Ask the user, and do not guess, which of these apply. Record the answers in the manifest.

| Category | Typical treatment |
|---|---|
| Target identity | Name the organisation `<target>`, its domain `<target>.com`, and its business units `BU A`, `BU B`, … Remove industry and sector words in both languages. |
| Customer data (emails, phones, names, files) | Collapse each list to a count line: "N phone numbers (withheld)". |
| Staff accounts and mailboxes | Collapse to counts. |
| Credentials, tokens, config keys | Collapse to counts. Never keep even partial values. |
| Schema (databases, tables, columns) | Collapse to counts, or replace with `[table]`. |
| Exploitation detail (payloads, commands, `curl`, SQL) | Remove the popovers, `<details>` blocks and `.mono` blocks that hold them. |
| Attacker indicators (IPs, domains) | Replace with a chip `[attacker indicator]`, or keep them if the audience needs them for blocking. |
| Impact statements | Keep, or replace with `[withheld]`, per the user. |
| Whole sections or pages | Replace everything under the heading with a "withheld" notice. Keep the heading and the slide count, so cross-references still resolve. |
| Screenshots | Draw boxes over sensitive regions, keyed to each image's content hash. An image whose hash is unknown becomes a placeholder box and is listed under Warnings. |
| Embedded PDFs | Remove the button, both `pdf-*` blocks and the handler. Old PDFs are unredacted. |

## 2. Write a script, not hand edits

Put a `redact.py` next to the report. It parses the HTML, applies rules keyed to element ids and classes (`.find#f-…`, `section#p3`, `.slide[data-i=…]`, `.sr-tip#…`), and writes both the output and the manifest. Re-running it on a new revision of the master must give the same result. Edit the rules, not the output.

Edit EN and ZH together: a rule that changes `<span class="en">` must change its `<span class="zh">` twin.

## 3. Verify before handing over, and record it in the manifest

1. **Pattern scan** over visible text, attribute values, inline scripts, SVG text and any extracted PDF text: emails, phone numbers, IDs of 9 or more digits, IPv4 addresses and host names not on the kept list, `curl`, `--resolve`, `UNION SELECT`, `token=`, credential patterns (AWS keys, JWTs, `Bearer`, private keys), the target's names in both languages, and staff account names. The result must be **0 remaining**.
2. **Removed-list check:** every distinct token that existed only inside a removed list must appear nowhere in the output.
3. **Structure check:** the `class="en"` count equals the `class="zh"` count; the slide count and the section ids are unchanged; the page opens with no console errors (headless Chrome).
4. **Still visible:** list what was deliberately kept, and the decisions still open with the user.

The manifest names the original and so is itself sensitive. Say so at its top, and tell the user not to send it with the redacted file.

## 4. Then pack

Run `scripts/pack_report.py` on the redacted file, once per recipient. See SKILL.md.
