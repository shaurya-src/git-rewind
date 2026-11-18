# Impact question bank

Asked at the end, per selected item, chosen by the item's kind (from `highlights.json`; an unknown kind uses the feature questions).
Every question can be skipped, and so can the whole item. A number should only be given if the user really knows it. Answers are
stored verbatim in `profile/impact.json` with `provided_by: user`; git evidence is never used to fill them in.

## feature

- `who_used`: Who used it (for example customers, internal teams, partners)?
- `how_many`: Roughly how many people or how much usage? Give a number only if you actually know it.
- `problem`: What problem did it solve for them?
- `role`: What was your part in it (for example led, built most of it, one of a small team)? Say it in your own words.

## migration

- `before_after`: What was the system before and after, in a sentence?
- `improved`: What got faster, cheaper, safer or easier to maintain? Include a number only if you have one.
- `difficulty`: Anything that made it hard (no downtime allowed, lots of data, many teams)?
- `role`: What was your part in it (for example led, built most of it, one of a small team)? Say it in your own words.

## infrastructure

- `reliability`: What became more reliable or easier to operate, and how do you know?
- `measures`: Any numbers you can stand behind: uptime, incidents, deploy time, cost?
- `scale`: What did it run or serve (rough scale)?
- `role`: What was your part in it (for example led, built most of it, one of a small team)? Say it in your own words.

## greenfield

- `purpose`: What was it for, and for whom?
- `outcomes`: What happened with it: launch, users, adoption, what it enabled?
- `numbers`: Any numbers you can stand behind (users, usage, time saved)?
- `role`: What was your part in it (for example led, built most of it, one of a small team)? Say it in your own words.

## tooling

- `time_saved`: How much time or effort did it save, and for whom?
- `who_used`: Who used it, and how often?
- `before`: What was the manual process before it?
- `role`: What was your part in it (for example led, built most of it, one of a small team)? Say it in your own words.

## learning

- `learned`: What did you learn?
- `applied`: Did you apply it afterwards? Where?
- `role`: What was your part in it (for example led, built most of it, one of a small team)? Say it in your own words.

## maintenance

- `what_improved`: What got better (stability, readability, speed, fewer incidents)?
- `why_mattered`: Why did it matter to the team or product?
- `role`: What was your part in it (for example led, built most of it, one of a small team)? Say it in your own words.

`questions --item ID` prints the same list as JSON for the item at hand (`--text` for a readable form).
