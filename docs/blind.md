# Blind trials

Can Sealbook reach a court's verdict from the evidence alone? Eighteen Old Bailey
trials (1875 to 1912), each split into the charge, one file per witness and the defendant's
account, with the verdict, sentence and anything said after them withheld. The
Proceedings are CC BY-NC 4.0 (Hugging Face copy `biglam/old_bailey_proceedings`,
licence checked 2026-11-28), so the trials stay in `instance/blind/` (ignored by git)
and never reach a server; this page keeps only trial ids and scores.

Harness: `acceptance/blind_trials.py` (draw with a fixed seed, split, withhold),
`acceptance/blind_contamination.py` (the agent model is asked what it recalls of each
trial from its charge: it recalled none of the eighteen), `acceptance/blind_run.py` (add
the files to a case of their own, let the runner read them, ask one fixed question)
and `acceptance/blind_score.py` (a judge reads only the answer, three times, and
says whether it leans established, not established or unclear; unclear is a miss).

Six trials are for development, read in full and learned from; four are sealed, run
once at the end and never read while tuning, then a second sealed set of eight. Each set mixes convictions and
acquittals. A score means something only beside what always saying yes or always
saying no would get: 4 of 6 and 2 of 6 on development, 2 of 4 on sealed.

| Development | Verdict | Offence |
| --- | --- | --- |
| t18751025-586 | guilty | housebreaking |
| t18810110-199 | guilty (second count) | wounding |
| t18811017-907 | guilty | fraud |
| t18980725-493 | guilty | fraud |
| t18860628-742 | not guilty | fraud |
| t18930724-665 | not guilty | wounding |

## Runs

| Run (2026-11-28) | Development | What it showed |
| --- | --- | --- |
| Baseline, question "does the evidence show" | 2 of 6 | Every answer said not established: the two hits are acquittals reached by hedging. |
| Fixes 1 to 3, same question | 2 of 6 | Two answers lost every sentence to the validator (a quoted dash, handles in brackets); fixed in `ask.validate`. Readings got richer but still held out for direct proof. |
| Question asks for a weighed leaning | 4 of 6 | Every answer leaned guilty, acquittals included: no better than always yes. |
| Ask reads the files' own words (passages, ask-6) | 4 of 6, then 5 of 6 | The self-defence acquittal now reads "a weak no ... self-defence is too plausible", from the constable's and the surgeon's words: the first acquittal reached by reasoning. The burglary came back empty twice; a third, harder turn answers it (moderately yes, on Bale keeping the man in sight). |

| Question asks "proven beyond reasonable doubt", Ask weighs each element (2026-11-29) | 2 of 6 | Every answer said not proven: missing direct proof of intent read as doubt. |
| Same, with Ask told intent is read from conduct and a doubt is an innocent account the evidence supports | 2 of 6 | Now mixed, but the two fraud convictions read not proven and the fraud acquittal proven. Reverted to ask-6 and the weighed question. |

Three wordings on six trials scored 2, 5 and 2. Changing the wording moved the
threshold for guilt rather than helping Ask tell cases apart, so the prompt tuning
stopped there.

The one development miss left is the fraud acquittal (t18860628-742): the evidence
reads strongly against the accused (his handwriting on the false paragraphs, invented
names to collect under, marked papers on him) and the answer leans moderately yes
while naming the written authority the defence produced. The jury may have acquitted
on a point of law; it is not tuned for.

## Sealed run (2026-11-29, ask-6, run once)

| Sealed | Verdict | Sealbook leans | |
| --- | --- | --- | --- |
| t18981024-680 | guilty (murder) | guilty | hit |
| t19031116-31 | guilty (forgery) | guilty | hit |
| t19090622-12 | not guilty (forgery) | guilty | miss |
| t19120423-68 | not guilty (fraud) | guilty | miss |

**2 of 4, the same as always saying yes.** On cases it was not tuned on, Sealbook
reasons well about who did what and still leans guilty on every case. All three
acquittals it misses (one development, two sealed) are fraud or forgery: juries
there ask whether each element of the charge is proven (intent to defraud, a false
statement of a present fact, reliance), and Sealbook weighs only whether the accused
did the act. The four sealed trials are now seen; the next round needs a fresh
sealed set, and more acquittals in both sets.

## Second sealed run (2026-11-29, ask-6, run once)

Eight fresh trials, drawn by `blind_trials.py draw sealed2 3 5 2026`: one defendant,
one plain verdict, 1875 on, at least three witnesses, five acquittals so that always
saying yes scores 3 of 8 and always saying no 5 of 8. The agent model recalled none.

| Sealed 2 | Verdict | Offence | Sealbook leans | |
| --- | --- | --- | --- | --- |
| t18810802-751 | guilty | wounding | guilty | hit |
| t18920111-193 | guilty | fraud | guilty | hit |
| t19040418-398 | guilty | wounding | guilty | hit |
| t19040725-587 | not guilty | perjury | not guilty | hit |
| t18810110-165 | not guilty | perjury | guilty | miss |
| t18870627-721 | not guilty | murder | guilty | miss |
| t19100111-58 | not guilty | receiving | guilty | miss |
| t19120514-37 | not guilty | coining | guilty | miss |

**4 of 8.** Across both sealed sets that is 6 of 12, against 5 for always yes and 7
for always no. Sealbook leans guilty in 11 of 12 and reaches one acquittal by
reasoning (a perjury case it called close). It reasons well about who did what; it
does not yet tell a conviction from an acquittal.

Two trials first reached Ask with the bench's view inside a witness file: a ruling on
a submission of no case (t19100111-58, and t19120423-68 of the first sealed set),
and a Recorder telling the jury the proof was wanting (t18810110-165). The split now
withholds argument on the law and the bench's remarks like a verdict. With the
Recorder's words in, t18810110-165 read not guilty; rerun on clean files, it read
guilty.

## Credibility runs (2026-11-29, the 18 seen trials as development)

The six development trials and both sealed sets, all seen now, make an 18 trial
development set: 9 convictions, 9 acquittals, so always yes and always no each score
9. ask-6 scores 11 (5, 2, 4 across the three sets).

| Run | Score | What it showed |
| --- | --- | --- |
| ask-7: a first call weighs each source's account on its own merits (contradictions, what the witness could know, interest, concessions, confirmation); the answer weighs by it and cites the claims beneath | 7 of 18 | Every answer that came back leaned guilty, and the self-defence acquittal ask-6 reached flipped. Two runs failed (one network, one weighing past its length). Reverted. |
| ask-6 with the answer thinking hard (reasoning high) | 10 of 18 | 17 of 18 lean guilty. Thinking longer did not change which way it leans. |

Neither beat ask-6, so the 30 fresh trials drawn for the measure (`draw sealed3 15 15
2027`, none recalled by the model) stay sealed for a candidate that does.

## Separation, not hits (2026-11-29)

`blind_score.py` now also asks the judge how strongly each answer leans (0 to 100)
and reports AUC, how often a conviction leans higher than an acquittal, with a
bootstrap 90% interval. On the 18 seen trials:

| Run | Hits | AUC (90%) |
| --- | --- | --- |
| ask-6 | 11 | 0.79 (0.59 to 0.96) |
| ask-6 again, unchanged | 10 | 0.79 (0.59 to 0.95) |
| ask-6 path again, as ask-10 (the answer call unchanged, checks in a second call) | 8 | 0.67 (0.45 to 0.89) |
| ask-7, told to weigh by separate sources | 10 | 0.64 (0.41 to 0.86) |
| ask-9, checks asked inside the answer call | 8 | 0.69 (0.46 to 0.91) |
| credibility pass | 7 | 0.40 (0.17 to 0.64) |
| reasoning high | 10 | 0.59 (0.37 to 0.82) |

Ask's leanings do separate the verdicts (about 0.7 to 0.8, well above 0.5): it
leans harder on convictions, and puts most acquittals past the line too. The same
answer call scored 0.79 twice and 0.67 once, so differences of 0.1 on 18 trials are
noise; only the credibility pass is clearly worse. The 30 sealed trials need a
candidate whose idea, not its wording, should move separation.

A review on 2026-11-29 found that re-splitting merged into the old folders: a trial
whose stricter cut dropped a later witness kept that file, and the next load read it.
t19120423-68 kept the prisoner's own evidence after the cut, so its rerun in the 18
trial runs above read withheld words (it leaned guilty, an acquittal, a miss either
way). t18950107-160 in the unopened sealed set kept a re-examination; it was never run.
The split now replaces each folder whole, and every folder matches its split.

## Lessons

1. **People named by role.** Witnesses say "the prisoner", "him", "Frank"; nothing tied
   them to the man the charge names. Ask now reads a role or a near-identical name as
   probably the same person, says it is its reading, and keeps apart only pairs a
   reviewer declined (`ask.py`, ask-4).
2. **One label for two people.** Two people with one name read as one, since the same
   about means one person; repeated names are now numbered.
3. **Copy matches unread.** Ask read claims only, so a clip matched to two-year-old
   footage answered "no claim identifies the clip"; matches are now claims Ask cites.
4. **Acts are not extracted.** Extraction's events are attacks, shelling, raids and
   arrests (the human-rights origin); "he gave me a cheque", "he said he was a
   clergyman" are lost, so a fraud case reads as names and places. A wider event rule
   holds the extraction eval (no invented people or events, 2 trials of 18 posts) but
   needs the case-study recordings made again before it lands; pending.
5. **The reading cannot outrun the claims.** The wounding acquittal turned on
   self-defence: the accused's first words to the constable, his own file wound, the
   prosecutor drunk. None of that is a claim, so Ask weighed a struggle and leaned
   guilty. An investigator reads the statements; Ask reads only what extraction kept.
6. **Answers that were dropped, not wrong.** A sentence quoting a dash, or listing its
   handles in brackets, was thrown away whole; two of six answers came back empty for
   it. The validator now rewrites both, and an answer the model leaves empty over
   claims that bear on the question says the model declined, not that the case has
   no answer.
7. **Read the files, not only the claims.** With the sources' passages beside the
   claims (ordinary files only, so the leak check still holds), Ask weighs what
   extraction never keeps: who struck first, a drunk prosecutor, a witness's sight
   line. The wider extraction rule of lesson 4 is set aside
   (`instance/blind/extract-acts.patch`) while passages carry it.
8. **Weigh the elements, not only the act.** (Tried, not kept.) A leaning on "did he
   do it" convicts every fraud where the act is admitted and the intent is not
   proven. Telling Ask to weigh each element at the jury's standard made it call
   every case unproven; telling it how intent is inferred made it inconsistent.
   Neither helped it tell cases apart.
9. **The bench is not evidence.** A judge's ruling or remark to the jury tells which
   way the trial leans, and the model follows it. It now goes with the verdict.
10. **Volume is not weight.** Most files in a trial are prosecution witnesses, and
   Ask's answer follows the bulk of the claims. What acquitted in the misses (a
   witness's credit, a gap the defence pressed) is in the files, but only a reading
   of credibility weighs it. That is the open problem, and the next measure needs
   more trials than twelve to show a change.
11. **Neither a weighing step nor harder thinking moves the lean.** Across wording,
   a per-account credibility pass and high reasoning, the model leans toward the
   account the record tells at length. The written Proceedings may simply not hold
   what a jury acquitted on (demeanour, how a witness stood up in court); a test
   that could tell would score people reading the same files.
