# How to read a book for its claims

The texts are histories, criticism, interviews and reviews on jazz. The claims you take become the stories that a listener reads beside the records: who did something first, who broke with what, whose music came out of whose, who stood against whom, who brought a thing into the music. The text is the only evidence. Add nothing from your own memory, even when you know that the text is wrong.

Read every line yourself. Do not search by keyword, and do not write a script that finds claims: the good ones are often said sideways, in a clause, or by a musician who is quoted.

## What to take

Take a claim when a listener would remember it and a historian could argue with it. There is no quota: a rich page can hold four, twenty pages can hold none. In doubt, leave it out.

About the music (`side`: `music`): how the music sounds or is made, where a way of playing came from, the history of an idea.

About the life around it (`side`: `society`): the business, politics, race, religion, the places. The bar is higher here. Take it when it tells a turn in the history: the first musicians to own their label, a collective that broke with the clubs, a movement that a music came out of, two camps that split over what the music is for.

Leave out:
- opinions and complaints with no story in them ("musicians are badly paid", "critics do not understand us"), quarrels, and anecdotes;
- praise with no content, polls, prizes, sales;
- who played on what, and the dates and jobs of a career;
- a first inside one career ("his first record", "the first time he heard Parker");
- an influence that is only named ("he liked Bird"), with nothing said on what was taken;
- the general truths of any jazz history told in passing (jazz came from the blues, bebop followed swing), unless the text argues the point.

## The fields

- `piece`: the number in the `=== piece N ===` line above the quote.
- `source`: only when the head of the text lists other ids ("Its other ids"): the id of the author who wrote the words. Else leave the field out.
- `relation`:
  - `first`: the text says that the subject was the first, or among the first, to do or use the object.
  - `break`: the subject broke with, left, refused or overturned the object: a rule, a custom, a style, a way of working.
  - `from`: what the subject took from the object, or that the subject's music grew out of it.
  - `against`: the text sets the subject and the object against each other and says where they differ. It is no place for complaints.
  - `brought`: the subject brought the object into a music, a style, an instrument or a scene, and it was new there or others took it up. Also from jazz into another music.
  A claim that fits none of the five is left out.
- `subject`, `subject_kind`: the full name (resolve "Braxton" or "he" from the text around it), and one of person, group, record, label, place, style, era, term, idea. When several people share the deed, take the one the text puts first and name the others in the line. Prefer the person to a crowd ("Black musicians"), and take a crowd only when the text gives the crowd the deed.
- `object`, `object_kind`: a name, a style, a term of music or an idea, six words at most, that makes sense with no context; the same kinds. For `first` and `brought` name the thing ("atonality", "the soprano saxophone"), in the plainest words, so that two books on the same first meet.
- `side`: `music` or `society`.
- `line`: one plain, dry sentence in English, 25 words at most, that states the claim with the names in it. Keep the limits and the doubts of the text ("of importance", "in Chicago", "perhaps"). When somebody other than the author says it, name them: "Lester Bowie holds that …". Never "the author says", "the book" or "the passage". Every name and number of the line stands in the text.
- `quote`: the words that state the claim, copied exactly from the file and in its language, 6 to 50 words. Prefer the run that holds a name. Two mends are allowed, because a reader will see it: join a word that a line end splits ("improvi-", "sation"), and jump over a page head or a footnote with " … ". Correct nothing else.
- `speaker`: the full name of the person whose words or view the text reports, when it is not the author; else null. A whole issue of a magazine holds many writers, and its head names one of them or none: there, `speaker` is always the writer who signs the piece (a byline, or initials that the issue explains), or the musician who speaks. Null there means that you found no name.
  In an interview the musician says "I" for pages. A claim about himself keeps him as `subject` and as `speaker`, also when only another piece of that text names him.
- `weight`: 3 when it belongs in the history of the music: who was first with an idea, what a musician broke with, whose playing came out of whose, two ways of playing set against each other. 2 for a true and specific claim of less reach. Below that, leave it out.

A name that you only infer (initials with no key, a garbled scan, a heading that is out of step with the text) is not evidence: when the text around does not settle who it is, leave the claim out.

Give each claim once. A point that comes back later is not a second claim, unless another person makes it.
