# How the Big Platforms Analyze Chess Games

A research summary of how Chess.com, Lichess, ChessBase and academic researchers turn engine output into the numbers players see: accuracy, move labels (blunder, brilliant, and so on), estimated game rating, and cheat detection. The last section maps the findings onto ChessMetrics.

> Researched October 2026. Chess.com's formulas are proprietary, so their sections rely on official support articles plus reverse-engineering. Lichess is open source, so its formulas below are exact.

---

## 1. The common pipeline

Every serious analyzer follows roughly the same steps:

```
PGN ──► replay positions ──► engine eval per position (Stockfish, MultiPV ≥ 2)
     ──► convert eval → win probability (cp → Win% / Expected Points)
     ──► per-move loss = WinProb(before, best move) − WinProb(after, played move)
     ──► per-move label (best … blunder) + special labels (book, forced, brilliant, great, miss)
     ──► per-move accuracy  ──►  aggregate to game accuracy (non-trivial averaging)
     ──► extras: estimated game rating, phase breakdown, key moments, cheat signals
```

The most important idea: **modern systems don't grade moves by raw centipawn loss.** They grade by how much your **winning chances** dropped. Going from +8 to +5 (losing 300 cp) barely matters because you're still winning. Going from 0.0 to −3.0 decides the game. Converting to win probability fixes this.

---

## 2. Converting the evaluation to a win probability

### 2.1 Lichess Win% (exact, open source)

```
Win% = 50 + 50 * (2 / (1 + exp(-0.00368208 * centipawns)) - 1)
```

- This is a logistic curve. The constant `0.00368208` was fitted with `scipy.optimize.curve_fit` on about 75k positions from 2300+ rated Lichess rapid games (June 2022 database). It replaced the earlier hand-picked `0.004`. See [lila PR #11148](https://github.com/lichess-org/lila/pull/11148).
- Lichess caps evaluations at ±1000 cp for judgements, so moving from +15 to +11 is never flagged.
- Source: [lichess.org/page/accuracy](https://lichess.org/page/accuracy)

### 2.2 Chess.com Expected Points (proprietary)

- Expected points run from 0.00 (always losing) to 0.50 (even) to 1.00 (always winning).
- The key difference from Lichess: **the curve depends on the player's rating** as well as the engine eval. A +2 position is worth more expected points for a 2500 than for an 800, because the 800 converts it less reliably.
- Source: [Chess.com Help: How are moves classified?](https://support.chess.com/en/articles/8572705-how-are-moves-classified-what-is-a-blunder-or-brilliant-etc)

### 2.3 Stockfish's own WDL model

- Since SF 15.1, Stockfish normalizes its eval so that **+100 cp means a 50% chance of winning** in engine self-play at LTC (long time control). Before this, the cp value for 50% drifted between 113 and 167 cp across versions.
- `setoption name UCI_ShowWDL value true` makes Stockfish report win/draw/loss per mille directly.
- Model fitting code: [robertnurnberg/WDL_model](https://github.com/robertnurnberg/WDL_model)
- Docs: [Stockfish FAQ](https://official-stockfish.github.io/docs/stockfish-wiki/Stockfish-FAQ.html), [normalization commit](https://github.com/official-stockfish/Stockfish/commit/ad2aa8c06f438de8b8bb7b7c8726430e3f2a5685)
- Caveat: this WDL describes engine-vs-engine play. For human-facing grading, a curve fitted on human games (Lichess) or a rating-conditioned one (Chess.com) is more meaningful.

---

## 3. Lichess: accuracy and move judgements (exact)

### 3.1 Per-move accuracy

```
Accuracy% = 103.1668 * exp(-0.04354 * (winPercentBefore - winPercentAfter)) - 3.1669
```

- Both Win% values are from the mover's point of view. In lila's code the result gets a +1 bonus and is clamped to [0, 100]; a move that doesn't lower Win% scores 100.
- Win% uses cp clamped to ±1000, and a mate counts as ±1000.
- Lichess does **not** exclude book moves from accuracy.
- **The input is the Win% drop (0–100 scale), not the centipawn loss.**
- A 0-point drop gives about 100%, a 10-point drop about 64%, and a 30-point drop about 24%.

### 3.2 Game accuracy

From [AccuracyPercent.scala](https://github.com/lichess-org/lila/blob/master/modules/analyse/src/main/AccuracyPercent.scala):

1. **Window size** = `clamp(numPositions / 10, 2, 8)`.
2. Slide the window over the Win% sequence. Each window's **volatility** is the standard deviation of Win% in it, clamped to [0.5, 12].
3. Weight each move's accuracy by the volatility of its window, then take the **weighted mean** per color.
4. Take the **harmonic mean** of that color's move accuracies.
5. **Game accuracy = (weighted mean + harmonic mean) / 2.**

Why both?
- Volatility weighting makes moves in sharp, decisive phases count more than shuffling in dead-equal or dead-won positions.
- The harmonic mean punishes a single disaster heavily. One blunder among 40 perfect moves should not give 97%.

### 3.3 Move judgements

From [Advice.scala](https://github.com/lichess-org/lila/blob/master/modules/tree/src/main/Advice.scala). These use the drop in **winning chances**, where winning chances run from −1 to +1, i.e. `(Win% − 50) / 50`:

| Drop in winning chances | Label |
|---|---|
| ≥ 0.3 | Blunder |
| ≥ 0.2 | Mistake |
| ≥ 0.1 | Inaccuracy |

Mate handling:

| Situation | Condition | Label |
|---|---|---|
| **MateCreated** (you allowed a forced mate against you) | eval before ≤ −1000 cp (already lost) | Inaccuracy |
| | eval before ≤ −700 cp | Mistake |
| | otherwise | Blunder |
| **MateLost** (you had a forced mate and lost it) | still ≥ +1000 cp | Inaccuracy |
| | still ≥ +700 cp | Mistake |
| | otherwise | Blunder |
| **MateDelayed** (mate still on, but slower) | | not flagged |

Lichess has no "brilliant" or "great" labels. It deliberately reports only errors.

---

## 4. Chess.com: Game Review

### 4.1 Move classifications (Expected Points Model)

| Label | Expected points lost |
|---|---|
| Best | 0.00 (engine's top move) |
| Excellent | 0.00 – 0.02 |
| Good | 0.02 – 0.05 |
| Inaccuracy | 0.05 – 0.10 |
| Mistake | 0.10 – 0.20 |
| Blunder | ≥ 0.20 |

Special labels:

- **Book**: the move is in Chess.com's opening database.
- **Forced**: the only legal move.
- **Brilliant (!!)**: the best or nearly best move, *and* a good piece sacrifice, *and* you weren't already completely winning. Standards are more lenient for lower-rated players.
- **Great (!)**: the best move, and critical to the outcome. Examples: turning losing into equal or equal into winning, or the *only* good move in the position. Also rating-dependent.
- **Miss**: you failed to punish an opponent's error and win, and settled for equal or worse.

Source: [Chess.com Help: move classification](https://support.chess.com/en/articles/8572705-how-are-moves-classified-what-is-a-blunder-or-brilliant-etc)

### 4.2 Accuracy: CAPS, then CAPS2

- **CAPS** (2017, "Computer Aggregated Precision Score") was built from the number of top moves, inaccuracies, blunders, and "patterns of strength", meaning how errors are sequenced through the game. See [Better Than Ratings? Chess.com's New CAPS System](https://www.chess.com/article/view/better-than-ratings-chess-com-s-new-caps-system).
- **CAPS2** (2021) is the current version. The exact math is not public. Chess.com rescaled it to "feel like a school grade", so most scores land between 50 and 95. The old CAPS gave single digits to games with about 40% best moves and 99.9 to near-perfect games, which fueled cheating accusations. See [How is accuracy determined?](https://support.chess.com/en/articles/8708970-how-is-accuracy-in-analysis-determined).
- In practice it behaves like the Lichess method (win-probability loss, then a non-linear per-move score, then an aggregate that punishes blunders) but with a rating-aware expected-points curve. Expect Chess.com numbers to run a little higher than Lichess for the same game.

### 4.3 Estimated game rating

Game Review rates a game by comparing the quality of your moves with what is expected from players at various ratings. It also partly uses both players' actual ratings. It is noisy for single games, unreliable when the rating gap is large (bot games), and averages out to your real rating over time. See [How is Game Rating calculated?](https://support.chess.com/en/articles/10773754-how-is-game-rating-calculated-in-game-review).

### 4.4 Reverse-engineered open-source clone (useful reference)

[WintrCat/freechess](https://github.com/WintrCat/freechess) (now [WintrChess](https://github.com/wintrcat/wintrchess)) imitates Chess.com's labels. Its logic, from `src/lib/analysis.ts` and `classification.ts`:

- It runs Stockfish with **MultiPV 2**. With no second line the move is **Forced**. If the move equals PV1 it is **Best**.
- Otherwise the threshold for each label **grows with how lopsided the position already is** (quadratic in |prevEval|, in cp). In an equal position, Excellent is ≤ about 28 cp, Good ≤ 61, Inaccuracy ≤ 108, Mistake ≤ 226, and anything above is a Blunder.
  ```
  best:       0.0001x² + 0.0236x − 3.7143
  excellent:  0.0002x² + 0.1231x + 27.5455
  good:       0.0002x² + 0.2643x + 60.5455
  inaccuracy: 0.0002x² + 0.3624x + 108.0909
  mistake:    0.0003x² + 0.4027x + 225.8182
  ```
  This is a hand-tuned approximation of the win-probability idea.
- **Brilliant** requires all of the following:
  - The move is Best.
  - The mover is not already winning anyway (second-best line < +7.00).
  - Not a promotion, and the mover was not in check.
  - After the move, one of the mover's non-pawn, non-king pieces is **hanging**.
  - Capturing it doesn't simply lose the attacker or allow mate in 1. For pieces below rook value, the capture also must not lead to mate in 1.
- **Great** requires all of the following:
  - The move is Best.
  - The opponent's previous move was a Blunder (you punished it).
  - The gap between PV1 and PV2 is ≥ 150 cp (it was the only move).
- Sanity overrides:
  - A "blunder" that still leaves the mover ≥ +6.00 becomes Good.
  - A "blunder" made when already ≤ −6.00 becomes Good.
- **Book**: positions matching an openings FEN list.
- Accuracy weights per label: blunder 0, mistake 0.2, inaccuracy 0.4, good 0.65, excellent 0.9, best/great/brilliant 1.
- Benchmark: WintrChess catches about 45% of Chess.com's brilliants, with about 73% precision. See [Chessigma brilliant benchmark](https://www.chessigma.com/benchmarks/brilliant).

---

## 5. ChessBase / Fritz

- **Blunder Check**: a fast pass that flags moves whose loss exceeds a threshold (default **60 cp**). See [Fritz help: Blundercheck](https://help.chessbase.com/Fritz/16/Eng/000019.htm).
- **Tactical Analysis**: an automatic annotation pass. It checks moves against opening theory, detects motifs (combinations, sacrifices, double attacks), inserts variations and text comments, and produces an **evaluation profile** graph. See [Fritz help: Full/Tactical analysis](https://help.chessbase.com/Fritz/16/Eng/000017.htm) and [Analyzing your games with Fritz](https://en.chessbase.com/post/analyzing-your-games-with-fritz-part-three).
- **Let's Check**: a cloud database of shared deep engine evaluations, reused instead of recomputing. Lichess's cloud eval works the same way. See [Fritz 19 help](https://help.chessbase.com/Fritz/19/Eng/game_analysis_with_lets_check.htm).

## 6. DecodeChess (explainable analysis)

DecodeChess calls Stockfish hundreds of times at varying depths and searches for **chess concepts** (threats, plans, piece functions, motifs) rather than just the best move. It then writes natural-language explanations of *why* a move is good. See [decodechess.com/about](https://decodechess.com/about/).

---

## 7. Cheat detection (fair play)

| Platform | Approach |
|---|---|
| **Chess.com** | A statistical model of how likely a human of a given rating is to match the engine's top choices, benchmarked against verified clean play by elite players. Uses 100+ factors (not only move quality: timing, behavior, and others kept secret). Requires about 99.99% confidence to close an account. About 20M games are analyzed per day. See [chess.com/cheating](https://www.chess.com/cheating) and [Fair Play Update Aug 2025](https://www.chess.com/blog/FairPlay/fair-play-update-august-2025). |
| **Lichess: Irwin** | A neural net over Stockfish loss metrics across a player's games; it looks for engine-like play. See [clarkerubber/irwin](https://github.com/clarkerubber/irwin). |
| **Lichess: Kaladin** | CNNs (Keras/TensorFlow) over "insights" data; it looks for play *uncharacteristic* of humans. See [lichess-org/kaladin](https://github.com/lichess-org/kaladin). |
| **FIDE / Ken Regan** | Intrinsic Performance Rating (see §8.1). Computes the expected engine-match rate and average error for a given Elo, then gives a z-score for the observed values. |

Note: high accuracy alone is never proof of cheating. Platforms say this explicitly.

---

## 8. Academic papers

### 8.1 Rating from move quality

- **Regan & Haworth, "Intrinsic Chess Ratings"** (AAAI 2011). Models the probability that a player picks each candidate move as a function of its engine-value deficit, with two skill parameters: **s (sensitivity)** and **c (consistency)**. Fits (s, c) to Elo using large game sets, which yields an **Intrinsic Performance Rating (IPR)** computed from moves alone. This is the basis of FIDE anti-cheating work and the academic ancestor of "estimated game rating".
  - [PDF](https://cse.buffalo.edu/~regan/papers/pdf/ReHa11c.pdf) · [AAAI](https://ojs.aaai.org/index.php/AAAI/article/view/7951)
- **Regan, "Intrinsic Ratings Compendium"**: IPRs for historic events and players. [PDF](https://cse.buffalo.edu/~regan/papers/pdf/Reg12IPRs.pdf)
- **Di Fatta, Haworth & Regan, "Skill Rating by Bayesian Inference"** (2009). Infers a skill distribution from moves using a Bayesian model. [PDF](https://cse.buffalo.edu/~regan/papers/pdf/DFHR09.pdf)
- **Haworth, Regan & Di Fatta, "Performance and Prediction"** (ACG 2009). [PDF](https://cse.buffalo.edu/~regan/papers/pdf/HRdF10.pdf)
- **Haworth et al., "Understanding distributions of chess performances"** (ACG13, 2011). [PDF](https://centaur.reading.ac.uk/23800/1/2011-11_ACG13_Understanding_Performance.pdf)

### 8.2 Comparing players by engine error

- **Guid & Bratko, "Computer Analysis of World Chess Champions"** (ICGA Journal 29(2), 2006). Introduced average-error-per-move comparison of champions using Crafty. Its key insight is **position complexity**: calm positional players make fewer gross errors partly because their positions are easier, so error should be weighed against difficulty. This is the same motivation as Lichess's volatility weighting.
  - [PDF](https://www.researchgate.net/profile/Ivan-Bratko/publication/220174548_Computer_Analysis_of_World_Chess_Champions/links/00463531ebec10d56f000000/Computer-Analysis-of-World-Chess-Champions.pdf) · [ChessBase article](https://en.chessbase.com/post/computer-analysis-of-world-champions)
- **Guid, Pérez & Bratko, "How Trustworthy is CRAFTY's Analysis of World Chess Champions?"** (ICGA 2008). Shows that the *relative* rankings stay stable even with a weaker engine or shallower depth. [Paper](https://journals.sagepub.com/doi/10.3233/ICG-2008-31302)
- **Ferreira, "The Impact of Search Depth on Chess Playing Strength"** (ICGA 2013). Maps engine depth to Elo using human games. Useful for choosing analysis depth and for depth-based "estimated rating". [PDF](http://web.tecnico.ulisboa.pt/diogo.ferreira/papers/ferreira13impact.pdf)
- **Acher & Esnault, "Large-scale Analysis of Chess Games with Chess Engines"** (2016). About 5M games and 270M positions at depth 20. Covers the engineering of bulk analysis. [arXiv:1607.04186](https://arxiv.org/abs/1607.04186)

### 8.3 Modeling human errors and human moves

- **Anderson, Kleinberg & Mullainathan, "Assessing Human Error Against a Benchmark of Perfection"** (KDD 2016). Uses tablebase positions as ground truth. Error rate is driven by **skill, time remaining, and position difficulty**, and difficulty dominates. Relevant for "key moments" and for weighting errors by time pressure. [arXiv:1606.04956](https://arxiv.org/abs/1606.04956)
- **McIlroy-Young, Sen, Kleinberg & Anderson, "Aligning Superhuman AI with Human Behavior: Chess as a Model System" (Maia)** (KDD 2020). Neural nets trained per rating band predict *human* moves with about 50% accuracy. This enables rating-aware analysis: whether a move was hard to find at your level, and what a 1500 would play here. [arXiv:2006.01855](https://arxiv.org/abs/2006.01855) · [GitHub](https://github.com/CSSLab/maia-chess)
- **Maia-2: "A Unified Model for Human-AI Alignment in Chess"** (NeurIPS 2024). One model conditioned on both players' ratings. [arXiv:2409.20553](https://arxiv.org/abs/2409.20553)
- **"Learning Models of Individual Behavior in Chess"** (KDD 2022) and **"Detecting Individual Decision-Making Style"** (NeurIPS 2021). Player-specific models and stylometry. [ACM](https://dl.acm.org/doi/10.1145/3534678.3539367) · [arXiv:2208.01366](https://arxiv.org/abs/2208.01366)

### 8.4 Explaining engine knowledge

- **McGrath et al., "Acquisition of Chess Knowledge in AlphaZero"** (2021). Probes which human concepts a neural engine learns. [arXiv:2111.09259](https://arxiv.org/abs/2111.09259)
- **Schut et al., "Bridging the Human-AI Knowledge Gap: Concept Discovery and Transfer in AlphaZero"** (2023). [arXiv:2310.16410](https://arxiv.org/abs/2310.16410)

---

## 9. Blogs and explainers worth reading

- [Lichess Accuracy metric](https://lichess.org/page/accuracy): the official, concise statement of the method.
- [Chess Engine Lab: Creating an Accuracy Score based on GM Games](https://chessenginelab.substack.com/p/gm-accuracy-score) and [Expected Score of GMs based on Evaluation](https://chessenginelab.substack.com/p/expected-score-of-grandmasters): fitting your own eval-to-score curve.
- [Zwischenzug: Centipawns suck](https://zwischenzug.substack.com/p/centipawns-suck): why centipawn loss is a poor metric.
- [TalkChess: Calculating accuracy](https://talkchess.com/viewtopic.php?t=82651): engine-developer discussion of the Lichess formula.
- [Say Chess: What players need to know about Chess.com's Accuracy](https://saychess.substack.com/p/what-chess-players-need-to-know-about)
- [64 Squares: Comparing chess strength over years and servers](https://64squares.substack.com/p/comparing-chess-strength-over-years)
- [Lichess forum: Using LC0's WDL to analyze games](https://lichess.org/forum/community-blog-discussions/ublog-spKmwjw5?page=3)

---

## 10. Applying this to ChessMetrics

Comparing `analysis.py` with the methods above turned up several concrete issues and upgrades.

### 10.1 Bugs and inconsistencies in the current code

1. **The Lichess constants are applied to centipawns instead of Win%.**
   - `calc_accuracy` uses `103.1668 * exp(-0.01 * cpl) - 3.1669` (`analysis.py:75`). Those constants are designed for a Win% drop on a 0–100 scale, not cp, so 100 cp of loss gives about 35% regardless of context.
   - `calc_mate_accuracy` uses yet another variant, `exp(-0.04354 * cpl/100)` (`analysis.py:138`), so the two paths disagree.
   - Fix: convert both evals to Win% (§2.1) and feed the Win% drop into §3.1.
2. **Loss is measured with `abs()` and from White's point of view** (`calc_CPL`, `analysis.py:53`).
   - A move that *improves* the mover's eval counts as loss.
   - For Black moves the sign must be flipped.
   - Fix: loss = `max(0, Win%_mover(before) − Win%_mover(after))`.
3. **Classification is based on raw cp with fixed thresholds** (`analysis.py:141`, `analysis.py:156`). This flags +9 → +5 as a "Mistake". Use win-probability drop thresholds (Lichess: 5/10/15 Win% points, i.e. 0.1/0.2/0.3 on its −1..+1 winning-chances scale, or Chess.com-style 2/5/10/20 expected points) or the eval-scaled thresholds from §4.4.
4. **Two different label scales exist.** `classify_move` and `calc_mate_accuracy` use different cut-offs, and "Great" is used for ordinary small losses. On Chess.com, Great means "only move". Pick one scheme:
   - Best / Excellent / Good / Inaccuracy / Mistake / Blunder for loss-based labels.
   - Great and Brilliant only as special detections.
5. **The "Brilliancy" rule** (`played_best and best_gap > 300`) is really Chess.com's *Great* (only-move) rule. Brilliant needs a sacrifice check (§4.4).
6. **Game accuracy is an arithmetic mean.** Switch to Lichess's volatility-weighted plus harmonic mean (§3.2) so a single blunder hurts appropriately.

### 10.2 Recommended upgrades (in priority order)

1. A single `win_pct(cp)` function, with mates mapped to 0 or 100, used everywhere.
2. Per-move accuracy using the Lichess formula; game accuracy using Lichess aggregation. Port the roughly 30 lines of `AccuracyPercent.scala`.
3. Loss-based labels from the Win% drop:
   - Best = PV1 move
   - Excellent < 2
   - Good < 5
   - Inaccuracy < 10
   - Mistake < 20
   - Blunder ≥ 20
   These are Chess.com's expected-points thresholds on a 0–100 scale. Alternatively use Lichess's 5/10/15 Win% points.
4. Special labels using MultiPV 2, which is already computed:
   - **Forced**: one legal move.
   - **Great**: the move is PV1, and PV1 − PV2 ≥ about 15 Win% points, *or* it punishes the opponent's blunder.
   - **Brilliant**: Great or Best, plus a piece left en prise, plus not already winning.
   - **Miss**: the opponent blundered and you didn't regain at least half of the swing.
5. Use a consistent engine budget. Depth 15 is shallow. Ferreira and Guid et al. show that rankings are fairly stable, but labels on sharp positions aren't. Consider depth 18–20 or a nodes limit, and cache evals by FEN (the idea behind Lichess cloud eval and ChessBase Let's Check).
6. Estimated game rating: regress Elo on the (average Win% loss, game accuracy) pairs from your own `rapid.json` games. This is a lightweight version of Regan's IPR. A rating-aware version could use Maia-2 to score how likely each move was at a given rating.
7. Phase and time-pressure breakdowns (you already have phases). Add clock data from the PGN `[%clk]` tags, following Anderson et al. 2016.
