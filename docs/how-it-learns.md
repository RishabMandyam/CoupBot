# How the bot learns to play Coup

This is a guided tour of the reinforcement learning in this repository. Each section introduces one idea, says why Coup needs it, and points to the code. You can read it without knowing any RL.

## 1. The setup: states, actions, rewards

Reinforcement learning is learning by trial and error. An **agent** looks at its situation, picks an **action**, and eventually receives a **reward**. It is never told the right move, only how things turned out.

For Coup:

| RL term | Here | Code |
|---|---|---|
| Environment | The rules | [`engine.py`](../coupbot/engine.py) |
| Observation | What one player may see, as a list of numbers | [`features.py`](../coupbot/features.py) |
| Action | One of 30 moves (62 in the expansion): income, steal from the player two seats left, challenge, block as Duke... | `engine.legal_mask` |
| Reward | +1 for winning; the losers split −1 between them | `vecenv._step` |
| Policy | A neural network: observation in, a probability for each action out | [`model.py`](../coupbot/model.py) |

Nothing in the reward mentions coins, bluffs or good challenges. Whatever the bot knows about those, it worked out from winning and losing.

**The observation is where cheating could creep in.** The function that builds it is handed the entire game, hidden cards included, and has to leave those out. `tests/test_features.py` re-deals every hidden card thousands of times and checks that the observation never changes.

## 2. Why Coup is harder than chess

In chess both players see everything, so every position has a best move. Coup is an **imperfect-information** game: the best move depends on what others believe about your cards.

That has a surprising consequence: **a good Coup player must be random.** If you claimed Duke only when you had it, nobody would ever challenge and nobody would fear a bluff. If you always claimed it, everyone would challenge. The right play is a mixture, and the correct mixture makes your opponent indifferent between challenging and letting it go.

So the goal is not "find the best move" but "find the best *probabilities*". When nobody can gain by changing their own, that is a **Nash equilibrium**. In a two-player zero-sum game, playing one means nobody can beat you in the long run. With three or more players that guarantee disappears, because two opponents can hurt you together, even without meaning to. For bigger tables we settle for "strong against many kinds of opponent".

This is why the policy outputs probabilities and the bot samples from them. Turn on **Advice** in a solo game to see them.

## 3. Self-play

There is no dataset of expert Coup, so the bot plays itself. As it improves, so does its opponent, and the difficulty always matches its level.

`Trainer.collect` runs 4,096 games side by side. Whichever seat must act, the same network is asked, seeing the table from that seat's point of view. To make that work, everything is **relative**: seat 1 is always "the player to my left", so one network can play every chair and every table size.

## 4. Learning from a win: the policy gradient

The basic recipe is almost embarrassingly simple:

> If an action led to a better result than expected, make it more likely. If worse, make it less likely.

"Than expected" does the heavy lifting. Winning from a hopeless position deserves more credit than winning from a dominant one. So a second network, the **critic**, predicts how well things will end, and the **advantage** of an action is how much better the future looks after it than before.

A game takes dozens of decisions and only the last one is rewarded, so which decisions get the credit? **Generalised advantage estimation** (`advantages` in [`train.py`](../coupbot/train.py)) blends two answers: trust the critic's opinion one step later (steady, but the critic may be wrong) or wait for the final result (correct, but very noisy). The `lam` parameter sets the mix.

One twist for multiplayer games: *my* next state is not the next row of the data. It is my next turn to decide, after everyone else has moved. That is why the function keeps a separate running total for each seat.

## 5. A critic that is allowed to peek

The critic is used only in training and never plays a move. So it is allowed to see everyone's cards (`observe_hidden`).

Suppose you claim the Duke and get caught. A blindfolded critic is as surprised as you are. A critic who can see that your opponent holds two Dukes already knew the bluff was likely to fail, because so few were left for you to have. Better judgement means less noise, which means faster learning. The policy still sees only what a player would, so the finished bot does not cheat. This is called an **asymmetric** or **privileged** critic.

## 6. PPO: do not overreact

One batch of games is a small, lucky-or-unlucky sample. Learn from it too hard and you wreck the policy that produced it.

**Proximal Policy Optimization** adds a brake: compare each action's new probability with its old one, and stop pushing once they differ by more than 20%. That is the `clip` in `Trainer.learn`. PPO is the workhorse of modern RL, from robots to language models, so it is a good one to know well.

## 7. Entropy: paying for unpredictability

Naive self-play has a famous failure. Think of rock-paper-scissors: you learn rock, your copy learns paper, you learn scissors, forever. Everyone gets better at beating yesterday's opponent and nobody gets better at the game.

The fix is a small bonus for **entropy**, a measure of how spread out the probabilities are. The policy is rewarded for being unpredictable as well as for winning, which pulls it out of the cycle and towards the balanced mixture. The bonus starts large and shrinks (`--entropy START END`), so the bot first explores and then commits.

**How big should the bonus be?** It has to be weighed against what a decision is worth. At a six-player table one decision moves your chances of winning less than it does head to head, so the same bonus buys far more randomness. Two short test runs made this plain. The one with the larger bonus won most of its two-, three- and four-player games against the other, yet only 0.1% at six players, where it threw cards away on random challenges. So `Trainer.learn` shrinks the bonus as the table grows.

**When should it stop?** The obvious plan is to shrink the bonus to almost nothing, so that the finished bot plays its best moves cleanly. That plan has a cost. Here the same bot trained on for 30 million two-player decisions with three different bonuses, and then each version was attacked by an exploiter (section 10) for 20 million:

| Bonus | Wins against *honest* | Exploiter wins |
|---|---|---|
| 0.005 | **84.7%** | 69.2% |
| 0.02 | 82.0% | **57.9%** |
| 0.05 | 78.6% | 62.3% |

The smallest bonus looks best against simple opponents and is the easiest to exploit: it has settled into habits. The largest wastes moves on noise. The middle one gives up a little against weak players and is much harder to beat. Each row is a single run, so trust the pattern more than the decimals. The included bot kept its bonus at 0.02 for its last 450 million decisions.

For years people believed ordinary methods like PPO could not handle bluffing games and that you needed specialised algorithms such as counterfactual regret minimisation, which powers the superhuman poker bots. [Rudolph et al.](https://arxiv.org/abs/2502.08938) ran thousands of comparisons and found that well-tuned policy gradient methods do as well or better. That result is why this project uses PPO.

## 8. Not everyone plays like you

An early version of this bot had an instructive flaw. It did well against bluffers, but at a six-player table of *completely honest* players it won 9% of games, about half its fair share. It had only ever met copies of itself, who bluff all the time, so it kept challenging people who never lied and paid a card each time.

Two changes addressed this:

- **Memory for habits.** The observation now includes how often each player has been caught bluffing, been proven honest, and challenged others during this game.
- **A varied crowd.** At a quarter of the training tables, some seats go to scripted players with random personalities, from saints to compulsive liars ([`scripted.py`](../coupbot/scripted.py)). At another 15% they go to earlier versions of the bot.

Together these let the bot start from a balanced strategy and adjust once it learns who it is dealing with.

## 9. Four lessons from training this bot

The code above looks tidy. Getting there was not. These are the mistakes that taught the most, and each is common in RL projects.

**The bot found a truce.** After one long run, copies of the bot played three-player games by swapping cards with the deck, every turn, until the 200-turn limit. That was all 2,500 games in the sample. It was not a bug in the learning: at a table of three, whoever strikes first weakens a rival and themselves, and the third player profits. Doing nothing was the clever answer to the question we had asked. The fix was to change the question, with a tiny cost for every turn taken (`--turn-cost`). RL optimises the reward you wrote, not the one you meant.

**The truce came back in disguise.** A later version trained for another 300 million decisions and looked as good or better on almost every test. At six players, though, a third of its games against itself never finished. Three turns in four were steals: coins went round in circles and nobody challenged. The cause was a rule meant as a safety net. A game cut off at 200 turns still paid a full win to whoever had the most cards and coins, so hoarding and waiting was a good plan. Now an unfinished game is a loss for everyone (`vecenv._step`), and with 150 million more decisions the habit was gone: in 2,500 six-player test games, none ran out of time.

The training log had shown nothing wrong. It averaged stalled games over all table sizes, and quick two-player games drowned out the slow ones. It now reports the largest tables separately. When an average looks fine, check what it is averaging.

**Fair is not always balanced.** Table sizes were drawn evenly, so each size got the same number of *games*. But long games contain far more decisions, and learning happens per decision. Two-player games ended up with 1.2% of the practice, and it showed. Now each table keeps its size, so each size gets the same number of decisions.

**Good numbers, broken bot.** The training code and the web server briefly disagreed about how to describe a game to the network, because old compiled code was still in use. Every win rate looked healthy, since training and evaluation shared the same mistake. In a browser the bot would have played nonsense. What gave it away was a small contradiction: the same bot behaved differently when run in two ways. `tests/test_vecenv.py` now checks that both see identical numbers. When two measurements disagree, stop and find out why.

## 10. How good is it, really?

This is the question to be most careful about, because the obvious test is useless: against itself, the bot always wins exactly its fair share.

**Fixed opponents** show progress, but they are weak and predictable, and players like them were part of training.

**An exploiter** is the serious test. Freeze the bot, then train a second network whose only goal is to beat it. The exploiter gets unlimited practice against an opponent that never adapts. If it can only manage slightly over 50%, the bot has no weakness that this much training can find. That is evidence rather than proof: a better exploiter could always turn up something new.

```bash
python -m coupbot.train --name exploiter --against models/coupbot.npz --resume models/coupbot.npz \
    --players 2 2 --millions 40 --entropy 0.01 0.001 --lr 2e-4
```

`--resume` starts the exploiter as a copy of its victim, so it can play from the first minute and spends all its practice on finding weaknesses. It makes a sharper test: against the first version of this bot, a copy reached 67% where a brand-new network reached 60%.

Compare attackers only when they had equal practice. The first finished version of this bot lost 67% of its games to an exploiter with 40 million decisions of training. The current version loses 64% to the same attack: a real gain, but a small one. The latest results are in the [README](../README.md#how-strong-is-it).

## 11. A second game for the same learner

The expansion has its own bot, and it shows which parts of this project are about Coup and which are about learning. Self-play, the advantage calculation, the peeking critic, PPO and the entropy bonus did not change by a single line. A new game needs only four things, collected in [`games.py`](../coupbot/games.py):

| Needed | Expansion's version |
|---|---|
| The rules | [`expansion/engine.py`](../coupbot/expansion/engine.py) |
| What a player can see | [`expansion/features.py`](../coupbot/expansion/features.py) |
| Scripted players to meet | [`expansion/scripted.py`](../coupbot/expansion/scripted.py) |
| Many games at once | [`expansion/vecenv.py`](../coupbot/expansion/vecenv.py) |

Three of its problems are worth knowing about.

**Twelve games in one.** Three cards can stand in for the Duke and four for the Ambassador, which makes twelve line-ups. Twelve separate bots would each get a twelfth of the practice and would have to discover bluffing twelve times. Instead there is one bot, whose observation says which cards are in play, and every new game draws a line-up at random. What it learns about the Captain in one line-up helps in the other eleven. This is called **multi-task** or **conditioned** learning.

**Knowing what others know.** In the classic game, only your own cards are secret. In the expansion, the Inquisitor sees one of yours, the Jester and the Socialist send cards round the table, and now it matters *who knows what*. The engine keeps a small table of it: for each player, which cards they have seen in each other hand. An entry says "sure" until that hand changes, and "maybe" after that. Each player's observation contains only their own row, plus which of their own cards somebody has seen. That second part is fair, because they were there when it happened, and it is useful: bluffing a card somebody knows you lack is a poor idea.

Bookkeeping like this goes wrong quietly. `tests/test_expansion.py` plays thousands of random games and checks after every move that whatever the table calls "sure" is really true, and that nothing a player should not know changes what they see.

**Enemies by appointment.** You can only attack the other side, and sides can be bought. So the same rival is a target one turn and untouchable the next. Nothing special was needed here: the list of legal moves changes, and the observation says who is on which side. The bot works out for itself what a change of sides is worth.

**What it made of the new rules.** Watching it play itself shows that the same network uses the expansion differently at different tables:

| Share of its turns | 2 players | 4 players | 6 players |
|---|---|---|---|
| Changing its own side | 1% | 8% | 13% |
| Changing someone else's | under 1% | 8% | 11% |
| Embezzling | under 1% | 7% | 10% |

With two players, sides are pointless: as soon as both are on the same one, nobody is protected. With six, changing sides decides who can attack whom, and every change pays into the reserve, which makes embezzling worthwhile. Nobody told it any of this.

## Experiments to try

Each takes a few minutes and teaches something. Results land in `runs/<name>/log.csv`.

1. **Remove the entropy bonus:** `--entropy 0 0`. Then train an exploiter against the result. How much more beatable is it?
2. **Blindfold the critic:** make `observe_hidden` write only zeros and watch `critic_r2`, the share of outcomes the critic can explain.
3. **Remove the crowd:** `--crowd 0 --old-selves 0`, then compare results against the `honest` opponent at six players.
4. **Change the reward:** pay the runner-up something in `vecenv._step`. Does the bot become more timid?
5. **Specialise:** train with `--players 2 2` only. Does it beat the all-round bot head to head? `python -m coupbot.evaluate A.npz --versus B.npz` will tell you.

## Going further

- **Recurrent memory.** The bot remembers through hand-picked counters. Replacing them with a GRU or transformer over the full history would let it notice patterns nobody thought to count.
- **Search.** Poker bots such as Libratus think during the game as well as before it. Sampling the hidden cards and looking a few moves ahead would do the same here.
- **Reading.** Sutton and Barto, [*Reinforcement Learning: An Introduction*](http://incompleteideas.net/book/the-book-2nd.html), is free online and covers sections 1 to 4 properly. [The 37 Implementation Details of PPO](https://iclr-blog-track.github.io/2022/03/25/ppo-implementation-details/) covers what papers leave out.
